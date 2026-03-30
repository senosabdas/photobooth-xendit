import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from .. import USERDATA_PATH

logger = logging.getLogger(__name__)
static_router = APIRouter(tags=["static"])

_WEB_PATH = Path(__file__).parent.parent.parent.resolve() / "web"
_SPA_INDEX = _WEB_PATH / "frontend" / "index.html"
_GATE_INDEX = _WEB_PATH / "gate" / "index.html"


@static_router.get("/private.css")
def ui_private_css():
    """
    if private.css exists return the file content, otherwise send empty response to avoid 404
    """
    path = Path(USERDATA_PATH, "private.css")
    headers = {"Cache-Control": "no-store, no-cache, must-revalidate"}
    if not path.is_file():
        return Response("/* placeholder. create private.css in userdata folder to customize css */", headers=headers)
    else:
        return FileResponse(path=path, headers=headers)


@static_router.get("/")
def index(request: Request):
    """Serve SPA or payment gate depending on session state."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    # If session paywall is not active, serve SPA directly
    if not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        return FileResponse(path=_SPA_INDEX, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        remaining = session_service.get_remaining_seconds(session_token)
        return _serve_spa_with_timer(remaining)

    # No valid session — show payment gate
    return FileResponse(path=_GATE_INDEX, headers={"Cache-Control": "no-store"})


def _serve_spa_with_timer(remaining_seconds: int) -> HTMLResponse:
    html = _SPA_INDEX.read_text(encoding="utf-8")

    timer_script = f"""<script>
(function(){{
  var timeLeft={remaining_seconds};
  function fmt(s){{var m=Math.floor(s/60),ss=s%60;return m+':'+(ss<10?'0':'')+ss;}}
  function mkEl(){{
    var d=document.createElement('div');
    d.id='__pb_timer__';
    d.style.cssText='position:fixed;top:14px;right:14px;z-index:2147483647;'
      +'background:rgba(0,0,0,0.72);color:#fff;padding:8px 20px;border-radius:24px;'
      +'font-family:monospace;font-size:15px;font-weight:700;letter-spacing:1px;'
      +'backdrop-filter:blur(12px);box-shadow:0 2px 16px rgba(0,0,0,0.45);'
      +'cursor:default;user-select:none;';
    document.body.appendChild(d);
    return d;
  }}
  window.addEventListener('load',function(){{
    var el=mkEl();
    el.textContent='\\u23f1 '+fmt(timeLeft);
    var iv=setInterval(function(){{
      timeLeft--;
      if(timeLeft<=0){{
        clearInterval(iv);
        document.cookie='pb_session=;path=/;max-age=0';
        location.replace('/');
        return;
      }}
      el.textContent='\\u23f1 '+fmt(timeLeft);
      el.style.background=timeLeft<=60?'rgba(200,30,30,0.88)':'rgba(0,0,0,0.72)';
    }},1000);
  }});
}})();
</script>"""

    html = html.replace("</body>", timer_script + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})
