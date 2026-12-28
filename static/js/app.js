// Smart Campus Lost & Found — Lightweight Client Helpers

function toggleSidebar() {
  const sb = document.getElementById("appSidebar");
  if (sb) {
    sb.classList.toggle("open");
  }
}

// Live image preview on file inputs
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-image-preview]").forEach((input) => {
    input.addEventListener("change", () => {
      const targetId = input.getAttribute("data-image-preview");
      const box = document.getElementById(targetId);
      if (!box) return;
      const img = box.querySelector("img");
      const file = input.files && input.files[0];
      if (file && img) {
        const reader = new FileReader();
        reader.onload = (e) => {
          img.src = e.target.result;
          box.style.display = "block";
        };
        reader.readAsDataURL(file);
      } else {
        box.style.display = "none";
      }
    });
  });

  // Dismiss buttons for flash alerts
  document.querySelectorAll("[data-dismiss-alert]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alert = btn.closest(".alert");
      if (alert) alert.remove();
    });
  });

  // Show / Hide password toggles
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.textContent = isHidden ? "Hide" : "Show";
    });
  });

  // Live password strength indicator
  document.querySelectorAll("[data-password-strength]").forEach((input) => {
    const meterId = input.getAttribute("data-password-strength");
    const meter = document.getElementById(meterId);
    if (!meter) return;
    const fill = meter.querySelector(".pw-meter-fill");
    const text = meter.querySelector(".pw-meter-text");

    input.addEventListener("input", () => {
      const v = input.value || "";
      let score = 0;
      if (v.length >= 8) score++;
      if (/[a-z]/.test(v) && /[A-Z]/.test(v)) score++;
      if (/\d/.test(v)) score++;
      if (/[^A-Za-z0-9]/.test(v)) score++;

      const levels = [
        { pct: "0%", color: "#e2e8f0", label: "" },
        { pct: "25%", color: "#e11d48", label: "Weak — add length, numbers & symbols" },
        { pct: "50%", color: "#d97706", label: "Fair — add uppercase or a symbol" },
        { pct: "75%", color: "#2563eb", label: "Good password" },
        { pct: "100%", color: "#059669", label: "Strong password" },
      ];
      const lvl = v.length === 0 ? levels[0] : levels[Math.max(1, score)];
      if (fill) {
        fill.style.width = lvl.pct;
        fill.style.background = lvl.color;
      }
      if (text) {
        text.textContent = lvl.label;
        text.style.color = lvl.color;
      }
    });
  });
});

