import html as _html
import logging
import smtplib
import subprocess
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import cast

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.orm import Session

from ..appconfig import appconfig
from ..database.database import engine
from ..database.models import CloudUpload, Mediaitem, ShareLimits
from ..database.types import MediaitemTypes
from ..utils.exceptions import WrongMediaTypeError
from ..utils.printer import PrinterStatus, get_printer_status
from .base import BaseService
from .sse import sse_service
from .sse.sse_ import SseEventQrTrigger, SseEventTranslateableFrontendNotification

logger = logging.getLogger(__name__)
TIMEOUT_PROCESS_RUN = 120  # increased for Niimbot thermal print jobs (can take 30-60s)


class ShareService(BaseService):
    def __init__(self):
        super().__init__()

        # common objects
        pass

        # custom service objects
        pass

    def start(self):
        super().start()
        pass
        super().started()

    def stop(self):
        super().stop()
        pass
        super().stopped()

    def share(self, mediaitem: Mediaitem, config_index: int = 0, parameters: dict[str, str] | None = None):
        """print mediaitem"""

        if not appconfig.share.sharing_enabled:
            sse_service.dispatch_event(SseEventTranslateableFrontendNotification(color="negative", message_key="share.service_disabled"))
            raise ConnectionRefusedError("The shareservice is disabled! Please enable it in the admin configuration before use.")

        # get config
        try:
            action_config = appconfig.share.actions[config_index]
        except Exception as exc:
            logger.critical(f"could not find action configuration with index {config_index}, error {exc}")
            raise exc

        # check for handlesOnlyImages and abort if media_type is not an image
        if action_config.handles_images_only and mediaitem.media_type not in (MediaitemTypes.image, MediaitemTypes.collage):
            # this action handles images only, so ensure it is an image, otherwise send SSE notification.
            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="negative",
                    message_key="share.wrong_media_type",
                    context_data={"action_name": action_config.name},
                )
            )
            raise WrongMediaTypeError(f"The action can handle only images but {mediaitem.media_type} was provided.")

        # check counter limit

        with Session(engine) as session:
            statement = select(ShareLimits).where(ShareLimits.action == action_config.name)
            results = session.scalars(statement)
            result = results.one_or_none()

        current_shares = result.count if result else 0
        last_used_at = result.last_used_at if result else None

        if self.is_quota_exceeded(current_shares, action_config.processing.max_shares):
            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="negative",
                    message_key="share.quota_exceeded",
                    context_data={"action_name": action_config.name, "quota": str(action_config.processing.max_shares)},
                )
            )

            raise BlockingIOError("Maximum number of Share/Print reached!")

        # block queue new prints until configured time is over
        remaining_s = self.remaining_time_blocked(action_config.processing.share_blocked_time, last_used_at)
        if remaining_s > 0:
            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="info",
                    message_key="share.blocked_request_ignored",
                    context_data={"remaining_s": f"{remaining_s:0.0f}"},
                )
            )

            raise BlockingIOError(f"Request ignored! Wait {remaining_s:.0f}s before trying again.")

        filename = mediaitem.processed.absolute()
        media_type = mediaitem.media_type
        action_config_name = action_config.name
        printer_name = appconfig.printer.printer_name

        # once unblocked, also check printer availability if configured:
        if appconfig.printer.check_if_printer_is_idle:
            try:
                printer_state, printer_state_raw = get_printer_status(printer_name)
                logger.debug(f"checked {printer_state=}, {printer_state_raw=}")
            except Exception as exc:
                raise RuntimeError(f"Failed getting printer status, error: {exc}! Maybe the printer '{printer_name}' does not exist?") from exc

            if printer_state is not PrinterStatus.OK:
                logger.warning(f"Print command failed because PrinterStatus is not OK, error: {printer_state_raw}")
                sse_service.dispatch_event(
                    SseEventTranslateableFrontendNotification(
                        color="negative",
                        message_key="share.printer_not_ready",
                        context_data={"action_name": action_config.name, "printer_name": printer_name},
                    )
                )
                raise BlockingIOError(f"Printer {printer_name} is not available! Please check power, connectivity, paper and cartridges.")

        # Handle qr_trigger share type — record for polling + dispatch SSE
        if action_config.processing.share_type == "qr_trigger":
            logger.info(f"qr_trigger: dispatching QrTrigger SSE for mediaitem {mediaitem.id}")
            from ..container import container as _container
            _container.r2_upload_service.set_qr_trigger(str(mediaitem.id))
            sse_service.dispatch_event(SseEventQrTrigger(mediaitem_id=str(mediaitem.id)))
            return {"qr_trigger": True, "mediaitem_id": str(mediaitem.id)}

        # Handle email share type — send photo as attachment via SMTP
        elif action_config.processing.share_type == "email":
            params = parameters or {}
            # Accept any common key the configured parameter might use (key field disallows
            # non-alphanumeric, so underscores aren't valid; we keep the underscore form too
            # for backward compat with anything that might still pass it).
            recipient = (
                params.get("recipientemail")
                or params.get("recipient_email")
                or params.get("mail")
                or params.get("email")
                or ""
            ).strip()
            if not recipient:
                sse_service.dispatch_event(SseEventTranslateableFrontendNotification(color="negative", message_key="share.process_failed"))
                raise ValueError("Email address is required to send a photo.")

            self._send_email(recipient, mediaitem)
            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="positive",
                    message_key="share.process_started",
                    context_data={"action_name": action_config.name},
                )
            )

        else:
            if parameters is None:
                share_parameters = {parameter.key: parameter.default for parameter in action_config.processing.parameters}
                logger.info(f"no share parameters given by user, continue using the defaults: {share_parameters}")
            else:
                share_parameters = parameters
                logger.info(f"share parameters given by user: {share_parameters}")

            share_parameters.pop("filename", None)  # if filename is configured by user, remove it, because the app sets it.

            try:
                formatted_command = str(action_config.processing.share_command).format(
                    filename=filename,
                    media_type=media_type.value,
                    action_config_name=action_config_name,
                    printer_name=appconfig.printer.printer_name,
                    printer_name_2=appconfig.printer.printer_name_2,
                    identifier=str(mediaitem.id),
                    **share_parameters,
                )
            except KeyError as exc:
                raise RuntimeError(f"Error in configuration! Parameter {exc} is defined in command but was not configured as parameter!") from exc
            except TypeError as exc:
                # usually this error is prevented by having the pattern= in the pydantic field in config already.
                raise RuntimeError(f"Error in configuration! Probably illegal parameter name defined, error: {exc}") from exc

            # command to be executed
            logger.info(f"executing command '{formatted_command}'")

            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="positive",
                    message_key="share.process_started",
                    context_data={"action_name": action_config.name},
                    spinner=True,
                )
            )

            try:
                completed_process = subprocess.run(
                    formatted_command,
                    capture_output=True,
                    check=True,
                    timeout=TIMEOUT_PROCESS_RUN,
                    shell=True,  # needs to be shell so a string as command is accepted.
                )

            except subprocess.CalledProcessError as exc:
                logger.error(f"Command failed: {exc.cmd}")
                logger.error(f"Return code: {exc.returncode}")
                logger.error(f"stdout: {exc.stdout}")
                logger.error(f"stderr: {exc.stderr}")

                sse_service.dispatch_event(SseEventTranslateableFrontendNotification(color="negative", message_key="share.process_failed"))

                raise RuntimeError(f"Process failed with exit code {exc.returncode}: {exc.stderr or exc.stdout}") from exc

            except Exception as exc:
                # other errors (timeout, OSError, etc.)
                logger.exception("Unexpected error running command")
                raise RuntimeError(f"Unexpected error running command: {exc}") from exc

            else:
                logger.info(f"cmd={completed_process.args}")
                logger.info(f"stdout={completed_process.stdout.decode(errors='replace')}")
                logger.debug(f"stderr={completed_process.stderr.decode(errors='replace')}")
                logger.info(f"command started successfully {mediaitem}")

        updated_current_shares = self.limit_counter_increment(action_config.name)

        if action_config.processing.max_shares > 0:
            # quota is enabled.
            sse_service.dispatch_event(
                SseEventTranslateableFrontendNotification(
                    color="info",
                    message_key="share.quota_notification",
                    context_data={
                        "action_name": action_config.name,
                        "current_shares": str(updated_current_shares),
                        "quota": str(action_config.processing.max_shares),
                    },
                )
            )

    def limit_counter_reset(self, field: str):
        try:
            with Session(engine) as session:
                statement = delete(ShareLimits).where(ShareLimits.action == field)
                result = cast(CursorResult, session.execute(statement))
                session.commit()

                logger.info(f"deleted {result.rowcount} items from ShareLimits")

        except Exception as exc:
            raise RuntimeError(f"failed to reset {field}, error: {exc}") from exc

    def limit_counter_reset_all(self):
        try:
            with Session(engine) as session:
                statement = delete(ShareLimits)
                result = cast(CursorResult, session.execute(statement))
                session.commit()
                logger.info(f"deleted {result.rowcount} entries from ShareLimits")

        except Exception as exc:
            raise RuntimeError(f"failed to reset ShareLimits, error: {exc}") from exc

    def limit_counter_increment(self, field: str) -> int:
        try:
            with Session(engine) as session:
                db_entry = session.get(ShareLimits, field)
                if not db_entry:
                    # add 0 to db
                    session.add(ShareLimits(action=field))

                statement = select(ShareLimits).where(ShareLimits.action == field)
                results = session.scalars(statement)
                result = results.one()
                result.count += 1
                result.last_used_at = datetime.now()
                session.add(result)
                session.commit()

                return result.count
        except Exception as exc:
            raise RuntimeError(f"failed to update ShareLimits, error: {exc}") from exc

    def is_quota_exceeded(self, current_shares: int, max_shares: int) -> bool:
        if max_shares > 0 and current_shares >= max_shares:
            return True
        else:
            return False

    def remaining_time_blocked(self, shall_block_time_s: int, last_used_at: datetime | None) -> float:
        if last_used_at is None:
            return 0.0

        delta = (datetime.now() - last_used_at).total_seconds()

        if delta >= shall_block_time_s:
            # last print is longer than configured time in the past - return 0 to indicate no wait time
            return 0.0
        else:
            # there is some time to wait left.
            return shall_block_time_s - delta

    def _send_email(self, recipient: str, mediaitem: Mediaitem) -> None:
        cfg = appconfig.email
        sender = cfg.sender_email.strip() or cfg.smtp_username.strip()
        photo_path = Path(mediaitem.processed)

        # Look up public URL from R2 upload (if uploaded)
        public_url = ""
        try:
            with Session(engine) as session:
                rec = session.query(CloudUpload).filter(CloudUpload.mediaitem_id == mediaitem.id).first()
                if rec and rec.status == "done" and rec.public_url:
                    public_url = rec.public_url
        except Exception as exc:
            logger.warning(f"could not look up CloudUpload for {mediaitem.id}: {exc}")

        # Decide whether to attach the file
        attach_file = False
        size_mb = 0.0
        if cfg.delivery_attach_file:
            try:
                size_mb = photo_path.stat().st_size / (1024 * 1024)
                if size_mb <= cfg.attach_max_size_mb:
                    attach_file = True
                else:
                    logger.info(f"file {photo_path.name} ({size_mb:.1f} MB) exceeds attach_max_size_mb ({cfg.attach_max_size_mb}), skipping attachment")
            except OSError as exc:
                logger.warning(f"could not stat {photo_path}: {exc}")

        # Decide whether to include link
        include_link = bool(cfg.delivery_include_link and public_url)
        # If neither attach nor link works, force attach as last resort (so user gets *something*).
        # If user disabled attach but link missing, fall back to attach to avoid an empty email.
        if not attach_file and not include_link and photo_path.is_file():
            logger.warning("neither attach nor link available — falling back to attach (size check ignored)")
            attach_file = True

        msg = self._build_email_message(
            sender=sender,
            recipient=recipient,
            cfg=cfg,
            photo_path=photo_path,
            attach_file=attach_file,
            public_url=public_url if include_link else "",
        )

        logger.info(
            f"Sending email to {recipient} from {sender} via {cfg.smtp_host}:{cfg.smtp_port} "
            f"(attach={attach_file} size={size_mb:.1f}MB, link={include_link})"
        )

        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                if cfg.smtp_username:
                    server.login(cfg.smtp_username, cfg.smtp_password)
                server.sendmail(sender, recipient, msg.as_string())
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                if cfg.smtp_use_tls:
                    server.starttls()
                if cfg.smtp_username:
                    server.login(cfg.smtp_username, cfg.smtp_password)
                server.sendmail(sender, recipient, msg.as_string())

        logger.info(f"Email sent successfully to {recipient}")

    @staticmethod
    def _build_email_message(
        sender: str,
        recipient: str,
        cfg,
        photo_path: Path,
        attach_file: bool,
        public_url: str,
    ) -> MIMEMultipart:
        """Build the MIME email with optional attachment and HTML template rendering."""
        # Outer container: multipart/mixed (so we can attach files alongside the body)
        outer = MIMEMultipart("mixed")
        outer["From"] = f"{cfg.sender_name} <{sender}>" if cfg.sender_name else sender
        outer["To"] = recipient
        outer["Subject"] = cfg.subject

        body_alt = MIMEMultipart("alternative")
        body_alt.attach(MIMEText(cfg.body_text, "plain", "utf-8"))

        if cfg.body_html_enabled and (cfg.body_html or "").strip():
            html_body = ShareService._render_html_body(
                template=cfg.body_html,
                cfg=cfg,
                recipient=recipient,
                photo_filename=photo_path.name,
                public_url=public_url,
                has_attachment=attach_file,
            )
            body_alt.attach(MIMEText(html_body, "html", "utf-8"))

        outer.attach(body_alt)

        if attach_file and photo_path.is_file():
            with open(photo_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f'attachment; filename="{photo_path.name}"')
            outer.attach(part)

        return outer

    @staticmethod
    def _render_html_body(
        template: str,
        cfg,
        recipient: str,
        photo_filename: str,
        public_url: str,
        has_attachment: bool,
    ) -> str:
        """Render the HTML template, filling placeholders. Photo block and download block are auto-built."""
        # Build photo_block: <img> only if we have a public URL (inline-via-cid is fragile across clients)
        if public_url:
            photo_block = (
                '<tr><td style="padding:24px 32px 8px 32px;text-align:center;">'
                f'<img src="{_html.escape(public_url)}" alt="Foto kamu" '
                'style="max-width:100%;height:auto;border-radius:14px;border:4px solid #ede9fe;'
                'box-shadow:0 8px 24px rgba(124,58,237,0.2);" />'
                "</td></tr>"
            )
        elif has_attachment:
            photo_block = (
                '<tr><td style="padding:20px 32px 8px 32px;text-align:center;">'
                '<div style="display:inline-block;background:#f5f3ff;border:2px dashed #c4b5fd;'
                'padding:18px 24px;border-radius:14px;color:#7c3aed;font-size:13px;font-weight:600;">'
                f"📎 Foto terlampir: {_html.escape(photo_filename)}"
                "</div></td></tr>"
            )
        else:
            photo_block = ""

        if public_url:
            download_block = (
                '<tr><td style="padding:8px 32px 24px 32px;text-align:center;">'
                f'<a href="{_html.escape(public_url)}" '
                'style="display:inline-block;background:linear-gradient(135deg,#7c3aed,#ec4899);'
                "color:#fff;text-decoration:none;padding:14px 28px;border-radius:100px;"
                'font-weight:700;font-size:14px;letter-spacing:0.3px;box-shadow:0 6px 16px rgba(124,58,237,0.35);">'
                "⬇️ Download Foto / Video</a></td></tr>"
            )
        else:
            download_block = ""

        try:
            return template.format(
                subject=_html.escape(cfg.subject),
                sender_name=_html.escape(cfg.sender_name),
                recipient=_html.escape(recipient),
                message=_html.escape(cfg.body_text),
                photo_block=photo_block,
                download_block=download_block,
                photo_url=_html.escape(public_url),
                photo_filename=_html.escape(photo_filename),
                date=datetime.now().strftime("%d %B %Y · %H:%M"),
            )
        except (KeyError, IndexError, ValueError) as exc:
            logger.error(f"HTML template render failed ({exc}) — falling back to plain body")
            return f"<html><body><pre>{_html.escape(cfg.body_text)}</pre></body></html>"

    def _print_timer_fun(self):
        ## thread to send updates to client about remaining blocked time
        pass
