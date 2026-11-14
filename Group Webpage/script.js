document.addEventListener("DOMContentLoaded", () => {
  const toggleButtons = document.querySelectorAll(".toggle-bio-btn");

  toggleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest(".member-card");
      const details = card.querySelector(".bio-details");
      const isHidden = details.classList.contains("hidden");

      if (isHidden) {
        details.classList.remove("hidden");
        button.textContent = "Hide Bio & Moodboard";
        button.setAttribute("aria-expanded", "true");
      } else {
        details.classList.add("hidden");
        button.textContent = "Show Bio & Moodboard";
        button.setAttribute("aria-expanded", "false");
      }
    });
  });
});