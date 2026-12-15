(() => {
  const runtime = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21";
  const model = "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task";
  const poses = {
    open_palm: { categories: ["Open_Palm"], prompt: "Show your ✋ open palm to trigger the camera" },
    peace: { categories: ["Victory"], prompt: "Show your ✌️ peace sign to trigger the camera" },
    both: { categories: ["Open_Palm", "Victory"], prompt: "Show ✋ or ✌️ to trigger the camera" },
  };

  window.pbArmHandTrigger = function (preview, content, setting, onTrigger) {
    const { categories: accepted, prompt } = poses[setting] || poses.open_palm;
    const popup = document.createElement("div");
    popup.setAttribute("role", "status");
    popup.style.cssText = "max-width:min(480px,calc(100% - 32px));box-sizing:border-box;"
      + "padding:16px 20px;border:1px solid #a78bfa;border-radius:16px;background:#181525;"
      + "color:#fff;text-align:center;box-shadow:0 8px 28px rgba(0,0,0,0.4)";
    const title = document.createElement("strong");
    title.style.cssText = "display:block;font-size:clamp(16px,4vw,22px);line-height:1.3";
    title.textContent = prompt;
    const detail = document.createElement("div");
    detail.style.cssText = "margin-top:6px;color:#ddd6fe;font-size:14px";
    detail.textContent = "Menyiapkan deteksi tangan…";
    popup.append(title, detail);
    content.prepend(popup);

    const previewUrl = preview.src;
    const canvas = document.createElement("canvas");
    canvas.style.cssText = preview.style.cssText;
    const context = canvas.getContext("2d");
    let active = true;
    let socket;
    let recognizer;
    let timeout;
    let decoding = false;
    let lastFrameAt = -Infinity;
    let lastDetectionAt = -Infinity;
    let heldPose;
    let heldSince;

    function stop() {
      if (!active) return;
      active = false;
      clearTimeout(timeout);
      socket?.close();
      recognizer?.close();
      canvas.remove();
    }

    function fallback() {
      if (!active) return;
      stop();
      preview.style.display = "";
      if (!preview.hasAttribute("src")) preview.src = previewUrl;
      title.textContent = "Deteksi tangan tidak tersedia";
      detail.textContent = "Tekan Mulai Sekarang untuk mengambil foto.";
    }

    function watchForFrames() {
      clearTimeout(timeout);
      timeout = setTimeout(fallback, 8000);
    }

    async function renderFrame({ data }) {
      const timestamp = performance.now();
      if (!active || decoding || timestamp - lastFrameAt < 66) return;
      decoding = true;
      lastFrameAt = timestamp;
      let frame;
      try {
        frame = await createImageBitmap(data);
        if (!active) return;
        if (canvas.width !== frame.width || canvas.height !== frame.height) {
          canvas.width = frame.width;
          canvas.height = frame.height;
        }
        context.drawImage(frame, 0, 0);
        if (!canvas.isConnected) {
          preview.after(canvas);
          preview.style.display = "none";
          detail.textContent = "Tahan pose sebentar untuk memulai countdown.";
        }
        watchForFrames();

        if (timestamp - lastDetectionAt > 350) heldPose = undefined;
        lastDetectionAt = timestamp;
        const { gestures } = recognizer.recognizeForVideo(canvas, timestamp);
        const candidates = gestures.flat();
        const match = candidates.find(({ categoryName, score }) =>
          categoryName === heldPose && score >= 0.75,
        ) || candidates.find(({ categoryName, score }) =>
          accepted.includes(categoryName) && score >= 0.75,
        );
        const pose = match?.categoryName;
        if (pose !== heldPose) {
          heldPose = pose;
          heldSince = timestamp;
        } else if (pose && timestamp - heldSince >= 700) {
          stop();
          onTrigger();
        }
      } catch {
        fallback();
      } finally {
        frame?.close();
        decoding = false;
      }
    }

    async function start() {
      timeout = setTimeout(fallback, 15000);
      try {
        const { FilesetResolver, GestureRecognizer } = await import(runtime + "/vision_bundle.mjs");
        if (!active) return;
        const files = await FilesetResolver.forVisionTasks(runtime + "/wasm");
        if (!active) return;
        const detector = await GestureRecognizer.createFromOptions(files, {
          baseOptions: { modelAssetPath: model },
          runningMode: "VIDEO",
          numHands: 2,
        });
        if (!active) {
          detector.close();
          return;
        }
        recognizer = detector;
        const stream = new URL(previewUrl);
        stream.pathname = stream.pathname.replace(/\.mjpg$/, "");
        stream.protocol = stream.protocol === "https:" ? "wss:" : "ws:";
        preview.removeAttribute("src");
        socket = new WebSocket(stream);
        socket.addEventListener("message", renderFrame);
        socket.addEventListener("close", fallback);
        socket.addEventListener("error", fallback);
        watchForFrames();
      } catch {
        fallback();
      }
    }

    start();
    return stop;
  };
})();
