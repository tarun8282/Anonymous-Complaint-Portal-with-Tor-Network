let authToken = null;
let currentCaptchaId = null;

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatMessageTime(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString();
}

document.addEventListener("DOMContentLoaded", () => {
    const rememberedToken = localStorage.getItem("auth_token");
    const tokenInput = document.getElementById("tokenInput");
    const dashboard = document.getElementById("dashboard");

    if (rememberedToken && tokenInput) {
        tokenInput.value = rememberedToken;
    }

    if (dashboard) {
        dashboard.classList.add("hidden");
    }

    wireEvents();
    loadCaptchaQuestion();
});

function wireEvents() {
    const generateButton = document.getElementById("btn-gen");
    const unlockButton = document.getElementById("btn-login");
    const submitButton = document.getElementById("btn-sub");
    const tokenInput = document.getElementById("tokenInput");

    if (generateButton) {
        generateButton.addEventListener("click", generateToken);
    }

    if (unlockButton) {
        unlockButton.addEventListener("click", unlockReporting);
    }

    if (submitButton) {
        submitButton.addEventListener("click", submitComplaint);
    }

    if (tokenInput) {
        tokenInput.addEventListener("keydown", event => {
            if (event.key === "Enter") {
                unlockReporting();
            }
        });
    }
}

function showDashboard() {
    const dashboard = document.getElementById("dashboard");
    if (!dashboard) return;
    dashboard.classList.remove("hidden");
    dashboard.classList.add("dashboard-enter");
    setTimeout(() => dashboard.classList.remove("dashboard-enter"), 420);
}

async function loadCaptchaQuestion() {
    const questionElement = document.getElementById("captchaQuestion");
    if (!questionElement) return;

    questionElement.textContent = "Loading verification...";

    try {
        const res = await fetch("/captcha");
        if (!res.ok) throw new Error("captcha endpoint failed");
        const data = await res.json();
        currentCaptchaId = data.captcha_id;
        questionElement.textContent = data.question || "Please solve the question below.";
    } catch (error) {
        questionElement.textContent = "Could not load verification question. Please refresh the page.";
        console.error("Captcha error", error);
    }
}

async function generateToken() {
    const answerInput = document.getElementById("captchaAnswer");
    const tokenOutput = document.getElementById("tokenOutput");

    if (!answerInput || !tokenOutput) return;
    if (!currentCaptchaId) {
        tokenOutput.textContent = "Verification is not ready yet. Please wait a moment.";
        return;
    }

    const answerValue = Number.parseInt(answerInput.value, 10);
    if (Number.isNaN(answerValue)) {
        tokenOutput.textContent = "Please enter a numeric answer before requesting your token.";
        return;
    }

    try {
        const res = await fetch("/generate-token", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                captcha_id: currentCaptchaId,
                captcha_answer: answerValue
            })
        });

        const data = await res.json();
        if (!res.ok) {
            tokenOutput.textContent = data.detail || "Verification did not pass. Try again.";
            await loadCaptchaQuestion();
            return;
        }

        tokenOutput.textContent = `Your access token is ${data.token}. Save it in a safe place.`;
        const tokenInput = document.getElementById("tokenInput");
        if (tokenInput) tokenInput.value = data.token;
        answerInput.value = "";
    } catch (error) {
        tokenOutput.textContent = "We could not connect to the server. Please try again.";
        console.error("Token generation error", error);
    }
}

async function unlockReporting() {
    const tokenInput = document.getElementById("tokenInput");
    if (!tokenInput) return;

    const token = tokenInput.value.trim();
    if (!token) {
        alert("Please paste your token first.");
        return;
    }

    try {
        const res = await fetch("/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token })
        });

        if (!res.ok) {
            alert("This token is invalid or expired.");
            return;
        }

        authToken = token;
        localStorage.setItem("auth_token", authToken);
        showDashboard();
        fetchHistory();
    } catch (error) {
        alert("Could not reach the server. Please check your connection and try again.");
        console.error("Login error", error);
    }
}

async function submitComplaint() {
    const titleField = document.getElementById("title");
    const descriptionField = document.getElementById("description");
    const fileInput = document.getElementById("attachment");
    const submitButton = document.getElementById("btn-sub");

    if (!titleField || !descriptionField) return;
    if (!authToken) {
        alert("Please unlock reporting before submitting a complaint.");
        return;
    }

    const title = titleField.value.trim();
    const description = descriptionField.value.trim();
    if (!title || !description) {
        alert("Please provide both a report title and description.");
        return;
    }

    const formData = new FormData();
    formData.append("token", authToken);
    formData.append("title", title);
    formData.append("description", description);

    if (fileInput && fileInput.files && fileInput.files.length > 0) {
        Array.from(fileInput.files).forEach(file => {
            formData.append("attachments", file);
        });
    }

    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = "Submitting your report...";
    }

    try {
        const res = await fetch("/submit-complaint", {
            method: "POST",
            body: formData
        });

        if (!res.ok) {
            let errorMessage = "Something went wrong while submitting your report.";
            try {
                const errorData = await res.json();
                if (errorData.detail) errorMessage = errorData.detail;
            } catch (parseError) {
                console.error("Could not parse submit error response", parseError);
            }
            alert(errorMessage);
            return;
        }

        alert("Your complaint has been submitted successfully.");
        titleField.value = "";
        descriptionField.value = "";
        if (fileInput) fileInput.value = "";
        fetchHistory();
    } catch (error) {
        alert("We could not submit your complaint right now. Please try again in a moment.");
        console.error("Submit complaint error", error);
    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.innerHTML = `
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
                    <line x1="22" y1="2" x2="11" y2="13"></line>
                    <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                </svg>
                Submit report securely
            `;
        }
    }
}

async function fetchHistory() {
    const historyList = document.getElementById("historyList");
    if (!historyList || !authToken) return;

    historyList.innerHTML = `<tr><td colspan="2" class="data-table__empty-cell">Loading your submissions...</td></tr>`;

    try {
        const res = await fetch("/my-complaints", {
            headers: { "X-Auth-Token": authToken }
        });

        if (!res.ok) {
            historyList.innerHTML = `<tr><td colspan="2" class="data-table__empty-cell">Could not load your submissions right now.</td></tr>`;
            return;
        }

        const data = await res.json();
        historyList.innerHTML = "";

        if (!Array.isArray(data) || data.length === 0) {
            historyList.innerHTML = `<tr class="data-table__empty"><td colspan="2">No submissions found yet.</td></tr>`;
            return;
        }

        data.forEach(item => {
            const row = document.createElement("tr");

            const titleCell = document.createElement("td");
            titleCell.className = "data-table__title";
            titleCell.setAttribute("data-label", "Report");
            titleCell.textContent = item.title || "Untitled report";

            const detailCell = document.createElement("td");
            detailCell.className = "data-table__desc";
            detailCell.setAttribute("data-label", "Details");

            const description = document.createElement("p");
            description.textContent = item.description || "No details provided.";
            detailCell.appendChild(description);

            const attachments = Array.isArray(item.attachments) ? item.attachments : (item.attachment_url ? [item.attachment_url] : []);
            if (attachments.length > 0) {
                const attachmentList = document.createElement("div");
                attachmentList.style.marginTop = "10px";
                attachments.forEach((url, index) => {
                    const attachmentWrap = document.createElement("p");
                    attachmentWrap.style.margin = "6px 0 0";
                    const attachmentLink = document.createElement("a");
                    attachmentLink.href = url;
                    attachmentLink.target = "_blank";
                    attachmentLink.rel = "noopener noreferrer";
                    attachmentLink.textContent = `View attachment ${index + 1}`;
                    attachmentWrap.appendChild(attachmentLink);
                    attachmentList.appendChild(attachmentWrap);
                });
                detailCell.appendChild(attachmentList);
            }

            const threadWrap = document.createElement("div");
            threadWrap.className = "discussion-wrap";
            threadWrap.innerHTML = `
                <p class="discussion-title">Conversation with admin</p>
                <div class="message-thread" id="user-thread-${item.id}">Loading messages...</div>
                <div class="message-compose">
                    <textarea class="input-control message-input" id="user-message-input-${item.id}" rows="2" placeholder="Reply to admin here"></textarea>
                    <button type="button" class="btn btn--outline message-send-btn" id="user-message-send-${item.id}">Send reply</button>
                </div>
            `;
            detailCell.appendChild(threadWrap);

            row.appendChild(titleCell);
            row.appendChild(detailCell);
            historyList.appendChild(row);

            loadUserComplaintMessages(item.id);
            const sendButton = document.getElementById(`user-message-send-${item.id}`);
            if (sendButton) {
                sendButton.addEventListener("click", () => sendUserComplaintMessage(item.id));
            }
        });
    } catch (error) {
        historyList.innerHTML = `<tr><td colspan="2" class="data-table__empty-cell">Could not load your submissions. Please try again.</td></tr>`;
        console.error("History fetch error", error);
    }
}

async function loadUserComplaintMessages(complaintId) {
    const thread = document.getElementById(`user-thread-${complaintId}`);
    if (!thread || !authToken) return;

    try {
        const res = await fetch(`/complaints/${complaintId}/messages`, {
            headers: { "X-Auth-Token": authToken }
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
                <p class="message-author">${message.sender_role === "admin" ? "Admin" : "You"}</p>
                <p class="message-text">${escapeHtml(message.message)}</p>
                <p class="message-time">${formatMessageTime(message.created_at)}</p>
            </div>
        `).join("");
    } catch (error) {
        thread.textContent = "Could not load messages";
        console.error("Load user messages error", error);
    }
}

async function sendUserComplaintMessage(complaintId) {
    const input = document.getElementById(`user-message-input-${complaintId}`);
    if (!input || !authToken) return;

    const message = input.value.trim();
    if (!message) {
        alert("Please write a message before sending");
        return;
    }

    try {
        const res = await fetch(`/complaints/${complaintId}/messages`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Auth-Token": authToken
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
        await loadUserComplaintMessages(complaintId);
    } catch (error) {
        alert("Could not send message right now");
        console.error("Send user message error", error);
    }
}