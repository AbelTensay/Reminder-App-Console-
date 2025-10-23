function setReminder() {
  const message = document.getElementById("message").value;
  const time = document.getElementById("time").value;
  const date = document.getElementById("date").value; // ADDED

  if (!message || !time) {
    alert("Please enter both message and time!");
    return;
  }

  // Display on UI
  const remindersDiv = document.getElementById("reminders");
  const reminderItem = document.createElement("p");
  // show date when provided
  reminderItem.innerText = date
    ? `⏰ ${message} at ${time} on ${date}`
    : `⏰ ${message} at ${time}`;
  remindersDiv.appendChild(reminderItem);

  // Send to backend (include date if provided)
  const payload = { message, time };
  if (date) payload.date = date;

  fetch("/add_reminder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })
    .then(res => res.json())
    .then(data => {
      if (data.status === "success") {
        console.log("✅ Reminder sent to server");
      } else {
        console.warn("Reminder error:", data);
        alert(data.message || "Failed to add reminder");
      }
    }).catch(err => {
      console.error("Add reminder failed:", err);
      alert("Failed to contact server");
    });

  document.getElementById("message").value = "";
  document.getElementById("time").value = "";
  document.getElementById("date").value = ""; // ADDED: clear date field
}

// create and show a modal alert on the page
function showModal(title, text) {
  // prevent creating multiple modals
  if (document.getElementById("reminder-modal")) return;

  const overlay = document.createElement("div");
  overlay.id = "reminder-overlay";
  Object.assign(overlay.style, {
    position: "fixed",
    inset: "0",
    backgroundColor: "rgba(0,0,0,0.5)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    zIndex: 9999
  });

  const modal = document.createElement("div");
  modal.id = "reminder-modal";
  Object.assign(modal.style, {
    backgroundColor: "#fff",
    padding: "20px",
    borderRadius: "8px",
    maxWidth: "90%",
    width: "400px",
    boxShadow: "0 6px 24px rgba(0,0,0,0.3)",
    textAlign: "left"
  });

  const h = document.createElement("h3");
  h.innerText = title;
  Object.assign(h.style, { margin: "0 0 10px 0" });

  const p = document.createElement("p");
  p.innerText = text;
  Object.assign(p.style, { margin: "0 0 12px 0" });

  const btn = document.createElement("button");
  btn.innerText = "Dismiss";
  Object.assign(btn.style, {
    padding: "8px 12px",
    borderRadius: "4px",
    border: "none",
    background: "#007bff",
    color: "#fff",
    cursor: "pointer"
  });
  btn.onclick = () => {
    document.body.removeChild(overlay);
  };

  modal.appendChild(h);
  modal.appendChild(p);
  modal.appendChild(btn);
  overlay.appendChild(modal);
  document.body.appendChild(overlay);
}

// poll server for queued notifications and show modal
function pollNotifications() {
  fetch("/notifications")
    .then(res => res.json())
    .then(data => {
      if (data && Array.isArray(data.notifications)) {
        data.notifications.forEach(n => {
          const text = n.message + (n.display ? ` — ${n.display}` : "");
          showModal("Reminder", text);
        });
      }
    })
    .catch(err => {
      console.error("Notifications poll error:", err);
    });
}

// start polling when page loads
window.addEventListener("load", () => {
  // poll every 2 seconds
  pollNotifications();
  setInterval(pollNotifications, 2000);
});
