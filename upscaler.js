window.FRUXA_UPSCALER = {
  run: function (fileInput, resSelect, sharpSelect, statEl, prevImg, dlLink) {
    const f = fileInput.files[0];
    if (!f) return alert("Pehle koi image select karein!");
    statEl.textContent = "Upscaling to 8K Ultra-HD...";
    dlLink.style.display = "none";
    const target = +resSelect.value, lvl = +sharpSelect.value, im = new Image();
    im.onload = () => {
      const r = im.height / im.width, w = target, h = Math.round(target * r);
      const cv = document.createElement("canvas"), cx = cv.getContext("2d");
      cv.width = w; cv.height = h;
      cx.imageSmoothingEnabled = true; cx.imageSmoothingQuality = "high";
      cx.filter = `contrast(${1 + lvl * 0.03}) saturate(${1 + lvl * 0.04})`;
      cx.drawImage(im, 0, 0, w, h);
      const id = cx.getImageData(0, 0, w, h), d = id.data, cp = new Uint8ClampedArray(d), amt = 0.25 * lvl;
      for (let y = 1; y < h - 1; y++) {
        for (let x = 1; x < w - 1; x++) {
          const i = (y * w + x) * 4;
          for (let c = 0; c < 3; c++) {
            const v = 5 * cp[i + c] - cp[i - 4 + c] - cp[i + 4 + c] - cp[i - w * 4 + c] - cp[i + w * 4 + c];
            d[i + c] = Math.min(255, Math.max(0, cp[i + c] + amt * (v - cp[i + c])));
          }
        }
      }
      cx.putImageData(id, 0, 0);
      cv.toBlob(b => {
        const u = URL.createObjectURL(b);
        prevImg.src = u; prevImg.style.display = "block";
        dlLink.href = u; dlLink.style.display = "block";
        statEl.textContent = `Ready! Upscaled to ${w}x${h} (8K Ultra-HD)`;
      }, "image/png");
    };
    im.src = URL.createObjectURL(f);
  }
};
