/* Interaktivitas ringan untuk CampusFind (Vanilla JS tanpa library eksternal) */

document.addEventListener("DOMContentLoaded", () => {
  // 1. Toggle menu navigasi di layar HP
  const navToggle = document.getElementById("navToggle");
  const navLinks = document.getElementById("navLinks");
  if (navToggle && navLinks) {
    navToggle.addEventListener("click", () => {
      navLinks.classList.toggle("open");
    });
  }

  // 2. Toggle form laporan (Hilang vs Ditemukan) & mode serah terima (Pegang Sendiri vs Pos Satpam)
  const reportTypeInputs = document.querySelectorAll('input[name="report_type"]');
  const foundOnlySection = document.getElementById("foundOnlySection");
  const handoverInputs = document.querySelectorAll('input[name="handover_mode"]');
  const dropoffFields = document.getElementById("dropoffFields");

  function syncReportForm() {
    const selectedType = document.querySelector('input[name="report_type"]:checked')?.value;
    if (foundOnlySection) {
      foundOnlySection.style.display = selectedType === "found" ? "block" : "none";
    }

    document.querySelectorAll(".type-card").forEach((card) => {
      card.classList.remove("active-red", "active-blue");
      const val = card.querySelector("input")?.value;
      if (val === selectedType) {
        card.classList.add(val === "lost" ? "active-red" : "active-blue");
      }
    });
  }

  function syncHandoverForm() {
    const selectedMode = document.querySelector('input[name="handover_mode"]:checked')?.value;
    if (dropoffFields) {
      dropoffFields.style.display = selectedMode === "dropoff" ? "grid" : "none";
    }
    document.querySelectorAll(".handover-card").forEach((card) => {
      card.classList.remove("active-blue");
      const val = card.querySelector("input")?.value;
      if (val === selectedMode) {
        card.classList.add("active-blue");
      }
    });
  }

  reportTypeInputs.forEach((el) => el.addEventListener("change", syncReportForm));
  handoverInputs.forEach((el) => el.addEventListener("change", syncHandoverForm));
  if (reportTypeInputs.length) syncReportForm();
  if (handoverInputs.length) syncHandoverForm();

  // 3. Preview foto barang sebelum di-upload
  const photoInput = document.getElementById("photoInput");
  const photoPreview = document.getElementById("photoPreview");
  if (photoInput && photoPreview) {
    photoInput.addEventListener("change", (event) => {
      const file = event.target.files?.[0];
      if (!file) {
        photoPreview.style.display = "none";
        return;
      }
      const reader = new FileReader();
      reader.onload = (e) => {
        photoPreview.src = e.target.result;
        photoPreview.style.display = "block";
      };
      reader.readAsDataURL(file);
    });
  }

  // 4. Tombol isi otomatis akun demo di halaman Login
  document.querySelectorAll("[data-demo-email]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const emailField = document.getElementById("loginIdentifier");
      const passField = document.getElementById("loginPassword");
      if (emailField && passField) {
        emailField.value = btn.getAttribute("data-demo-email");
        passField.value = btn.getAttribute("data-demo-pass");
      }
    });
  });
});
