document.addEventListener('DOMContentLoaded', () => {
    const loadBtn = document.getElementById('btn-load');
    if (loadBtn) {
        loadBtn.addEventListener('click', loadComplaints);
    }
});

let currentAdminToken = "";

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function renderAttachmentBlock(attachmentUrl, labelText = "Evidence attachment") {
    if (!attachmentUrl) return "";

    const safeUrl = escapeHtml(attachmentUrl);
    const lower = attachmentUrl.toLowerCase();
    const isImage = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"].some(ext => lower.endsWith(ext));

    if (isImage) {
        return `
            <div class="evidence-block">
                <p class="evidence-label">${escapeHtml(labelText)}</p>
                <a class="evidence-link" href="${safeUrl}" target="_blank" rel="noopener noreferrer">Open full image</a>
                <img class="evidence-preview" src="${safeUrl}" alt="Evidence attachment preview" loading="lazy">
            </div>
        `;
    }

    return `
        <div class="evidence-block">
            <p class="evidence-label">${escapeHtml(labelText)}</p>
            <a class="evidence-link" href="${safeUrl}" target="_blank" rel="noopener noreferrer">Open attachment</a>
        </div>
    `;
}

async function loadComplaints() {
    const token = document.getElementById("admT").value;
    const list = document.getElementById("list");

    if (!token) {
        alert("Please enter the admin token.");
        return;
    }

    currentAdminToken = token;
    list.innerHTML = "<p class='loading-hint' role='status'>Loading inbox…</p>";

    try {
        const res = await fetch("/admin/complaints", {
            method: "GET",
            headers: { "X-Admin-Token": token }
        });

        if (res.ok) {
            const data = await res.json();
            list.innerHTML = "";

            if (!Array.isArray(data) || data.length === 0) {
                list.innerHTML = "<p class='empty-hint'>No complaints found</p>";
                return;
            }

            data.forEach(c => {
                const card = document.createElement("div");
                card.className = "complaint-item";

                const statusText = c.status || "submitted";
                const isSolved = statusText.toLowerCase() === 'solved';
                const attachments = Array.isArray(c.attachments) ? c.attachments : [];
                const fallbackAttachment = c.attachment_url || c.attachment || c.file_url || "";
                const allAttachments = attachments.length > 0 ? attachments : (fallbackAttachment ? [fallbackAttachment] : []);
                const attachmentBlock = allAttachments
                    .map((url, index) => renderAttachmentBlock(url, `Evidence file ${index + 1}`))
                    .join("");
                
                card.innerHTML = `
                    <div class="complaint-header">
                        <span class="complaint-title">${escapeHtml(c.title || "Untitled report")}</span>
                        <span class="timestamp">${new Date(c.created_at).toLocaleDateString()}</span>
                    </div>
                    <p class="complaint-body">${escapeHtml(c.description || "No description provided")}</p>
                    ${attachmentBlock}
                    <div class="discussion-wrap">
                        <p class="discussion-title">Conversation with reporter</p>
                        <div class="message-thread" id="admin-thread-${c.id}">Loading messages...</div>
                        <div class="message-compose">
                            <textarea class="input-control message-input" id="admin-message-input-${c.id}" rows="2" placeholder="Ask for more details"></textarea>
                            <button type="button" class="btn btn--outline message-send-btn" id="admin-message-send-${c.id}">Send message</button>
                        </div>
                    </div>
                    <div class="status-tag ${isSolved ? 'status-solved' : 'status-submitted'}">${escapeHtml(statusText)}</div>
                `;

                if (!isSolved) {
                    const solveBtn = document.createElement("button");
                    solveBtn.textContent = "Mark as Solved";
                    solveBtn.className = "solve-btn";
                    solveBtn.onclick = () => markAsSolved(c.id, token);
                    card.appendChild(solveBtn);
                }

                list.appendChild(card);

                loadAdminComplaintMessages(c.id);
                const sendButton = document.getElementById(`admin-message-send-${c.id}`);
                if (sendButton) {
                    sendButton.addEventListener("click", () => sendAdminComplaintMessage(c.id));
                }
                const messageInput = document.getElementById(`admin-message-input-${c.id}`);
                if (messageInput) {
                    messageInput.addEventListener("keydown", event => {
                        if (event.key === "Enter" && !event.shiftKey) {
                            event.preventDefault();
                            sendAdminComplaintMessage(c.id);
                        }
                    });
                }
            });

            const withAttachments = data.filter(c => {
                if (Array.isArray(c.attachments) && c.attachments.length > 0) return true;
                return Boolean(c.attachment_url || c.attachment || c.file_url);
            }).length;
            if (withAttachments === 0) {
                const hint = document.createElement("p");
                hint.className = "empty-hint";
                hint.textContent = "No evidence file is attached to the currently loaded complaints";
                list.prepend(hint);
            }
        } else {
            const err = await res.json();
            alert("Error: " + (err.detail || "Unauthorized"));
        }
    } catch (e) {
        alert("Network Error");
    }
}

async function loadAdminComplaintMessages(complaintId) {
    const thread = document.getElementById(`admin-thread-${complaintId}`);
    if (!thread || !currentAdminToken) return;

    try {
        const res = await fetch(`/admin/complaints/${complaintId}/messages`, {
            headers: { "X-Admin-Token": currentAdminToken }
        });
        if (!res.ok) {
            thread.textContent = "Could not load messages";
            return;
        }

        const messages = await res.json();
        if (!Array.isArray(messages) || messages.length === 0) {
            thread.innerHTML = `<p class="message-empty">No messages yet</p>`;
            return;
        }

        thread.innerHTML = messages.map(message => `
            <div class="message-bubble ${message.sender_role === "admin" ? "message-admin" : "message-user"}">
                <p class="message-author">${message.sender_role === "admin" ? "You" : "Reporter"}</p>
                <p class="message-text">${escapeHtml(message.message)}</p>
                <p class="message-time">${new Date(message.created_at).toLocaleString()}</p>
            </div>
        `).join("");
    } catch (error) {
        thread.textContent = "Could not load messages";
        console.error("Load admin messages error", error);
    }
}

async function sendAdminComplaintMessage(complaintId) {
    const input = document.getElementById(`admin-message-input-${complaintId}`);
    if (!input || !currentAdminToken) return;

    const message = input.value.trim();
    if (!message) {
        alert("Please write a message before sending");
        return;
    }

    try {
        const res = await fetch(`/admin/complaints/${complaintId}/messages`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Admin-Token": currentAdminToken
            },
            body: JSON.stringify({ message })
        });
        if (!res.ok) {
            let messageText = "Could not send message";
            try {
                const errorData = await res.json();
                if (errorData.detail) messageText = errorData.detail;
            } catch (_error) {
                // noop
            }
            alert(messageText);
            return;
        }

        input.value = "";
        await loadAdminComplaintMessages(complaintId);
    } catch (error) {
        alert("Could not send message right now");
        console.error("Send admin message error", error);
    }
}

async function markAsSolved(complaintId, token) {
    if (!confirm("Mark as solved?")) return;
    try {
        const res = await fetch(`/admin/complaints/${complaintId}/solve`, {
            method: "PATCH",
            headers: { "X-Admin-Token": token }
        });
        if (res.ok) loadComplaints();
    } catch (e) {
        alert("Update failed");
    }
}
