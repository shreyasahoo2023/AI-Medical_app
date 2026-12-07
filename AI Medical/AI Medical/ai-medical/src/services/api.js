/**
 * HTTP client for the AI Medical FastAPI backend.
 * Keeps error shapes explicit so UI states distinguish network errors,
 * file validation rejections, and unconfigured Vision AI providers.
 */

const LOCAL_API_BASE = "http://127.0.0.1:8000";
const PROD_RENDER_API_BASE = "https://ai-medical-app-iygt.onrender.com";
const GUEST_SESSION_STORAGE_KEY = "ai-medical-guest-session";

export const DEFAULT_VISION_PROVIDER = "gemini";

export const VISION_PROVIDERS = [
  {
    id: "gemini",
    code: "01",
    name: "Google Gemini Vision",
    shortLabel: "Gemini Vision",
    badge: "Full Multimodal AI",
    description:
      "Reads lab reports, prescriptions, and diagrams with Hindi/Bengali translation and grounded Document Chatbot.",
  },
];

function getGuestSessionId() {
  if (typeof window === "undefined") return "";
  try {
    let id = window.localStorage.getItem(GUEST_SESSION_STORAGE_KEY);
    if (!id) {
      id = window.crypto.randomUUID();
      window.localStorage.setItem(GUEST_SESSION_STORAGE_KEY, id);
    }
    return id;
  } catch {
    return "";
  }
}

export function getApiBaseUrl() {
  // Production: Always use the correct Render backend
  if (typeof window !== "undefined") {
    const host = window.location.hostname;

    if (host && host !== "localhost" && host !== "127.0.0.1") {
      return "https://ai-medical-app-iygt.onrender.com";
    }
  }

  // Local development
  const configured = import.meta.env?.VITE_API_URL;

  if (configured) {
    return configured.replace(/\/+$/, "");
  }

  return LOCAL_API_BASE;
}

export class ApiError extends Error {
  constructor({ status = 0, code = "api_error", message = "Request failed.", validatedDocument = null }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.validatedDocument = validatedDocument;
  }
}

function buildHeaders(authToken, extra = {}) {
  const headers = { ...extra };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  } else {
    const guestSession = getGuestSessionId();
    if (guestSession) headers["X-Guest-Session"] = guestSession;
  }
  return headers;
}

function parseErrorPayload(status, payload, fallbackMessage) {
  const detail = payload?.detail ?? payload;
  if (detail && typeof detail === "object") {
    return new ApiError({
      status,
      code: detail.error || (status === 429 ? "rate_limited" : "api_error"),
      message: detail.message || fallbackMessage,
      validatedDocument: detail.validated_document || null,
    });
  }
  return new ApiError({
    status,
    code:
      status === 503
        ? "vision_provider_not_configured"
        : status === 429
          ? "rate_limited"
          : status >= 400 && status < 500
            ? "validation_error"
            : "api_error",
    message: typeof detail === "string" ? detail : fallbackMessage,
  });
}

async function requestJson(path, { method = "GET", body, authToken, timeoutMs = 15000, signal } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (signal) {
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  try {
    const res = await fetch(`${getApiBaseUrl()}${path}`, {
      method,
      headers: buildHeaders(authToken, body ? { "Content-Type": "application/json" } : {}),
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const text = await res.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { detail: text };
      }
    }

    if (!res.ok) {
      throw parseErrorPayload(res.status, data, `Backend responded with HTTP ${res.status}.`);
    }
    return data;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err?.name === "AbortError") {
      throw new ApiError({
        status: 408,
        code: "timeout",
        message: "Request timed out while waiting for the FastAPI backend.",
      });
    }
    throw new ApiError({
      status: 0,
      code: "network_error",
      message:
        "Cannot reach the FastAPI backend at " +
        getApiBaseUrl() +
        ". Start uvicorn on port 8000 or check VITE_API_URL.",
    });
  } finally {
    clearTimeout(timer);
  }
}

function uploadMultipartWithProgress(path, formData, { onProgress, authToken, timeoutMs = 90000 } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getApiBaseUrl()}${path}`, true);
    xhr.timeout = timeoutMs;
    if (authToken) {
      xhr.setRequestHeader("Authorization", `Bearer ${authToken}`);
    } else {
      const guestSession = getGuestSessionId();
      if (guestSession) xhr.setRequestHeader("X-Guest-Session", guestSession);
    }
    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && typeof onProgress === "function") {
        const pct = Math.min(100, Math.round((evt.loaded / evt.total) * 100));
        onProgress(pct);
      }
    };

    xhr.onload = () => {
      let data;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = { detail: xhr.responseText };
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        if (typeof onProgress === "function") onProgress(100);
        resolve(data);
      } else {
        reject(
          parseErrorPayload(
            xhr.status,
            data,
            `Backend responded with HTTP ${xhr.status}.`
          )
        );
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiError({
          status: 0,
          code: "network_error",
          message:
            "Could not connect to FastAPI backend at " +
            getApiBaseUrl() +
            ". Make sure the backend server is running.",
        })
      );
    };

    xhr.ontimeout = () => {
      reject(
        new ApiError({
          status: 408,
          code: "timeout",
          message: "Analysis timed out. Try a smaller file or clearer image.",
        })
      );
    };

    xhr.send(formData);
  });
}

export async function synthesizeVoiceSpeech({ text, language = "en", authToken, signal }) {
  const res = await fetch(`${getApiBaseUrl()}/api/voice/synthesize`, {
    method: "POST",
    headers: buildHeaders(authToken, { "Content-Type": "application/json" }),
    body: JSON.stringify({ text, language }),
    signal,
  });
  if (!res.ok) {
    throw new ApiError({
      status: res.status,
      code: "tts_error",
      message: `Voice synthesis failed (HTTP ${res.status}).`,
    });
  }
  return res.blob();
}

export async function synthesizeDrawingSpeech({ text, language = "en", authToken, signal }) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 180000);
  if (signal) {
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  try {
    const res = await fetch(`${getApiBaseUrl()}/api/voice/drawing-synthesize`, {
      method: "POST",
      headers: buildHeaders(authToken, { "Content-Type": "application/json" }),
      body: JSON.stringify({ text, language }),
      signal: controller.signal,
    });
    if (!res.ok) {
      let payload = null;
      try {
        payload = await res.json();
      } catch {
        // The status code is enough to report a safe, generic synthesis error.
      }
      const detail = payload?.detail;
      throw new ApiError({
        status: res.status,
        code: detail?.error || "drawing_tts_error",
        message:
          detail?.message ||
          `Multilingual voice generation failed (HTTP ${res.status}).`,
      });
    }
    return await res.blob();
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err?.name === "AbortError") {
      throw new ApiError({
        status: 408,
        code: "drawing_tts_timeout",
        message: "Multilingual voice generation timed out. Your written explanation is still available.",
      });
    }
    throw new ApiError({
      status: 0,
      code: "network_error",
      message: "Cannot reach the multilingual voice service. Your written explanation is still available.",
    });
  } finally {
    clearTimeout(timeout);
  }
}

export function fetchHealth(options = {}) {
  return requestJson("/health", { ...options, timeoutMs: 5000 });
}

export function inspectDocumentUpload(file, options = {}) {
  const formData = new FormData();
  formData.append("file", file);
  return uploadMultipartWithProgress("/api/documents/upload", formData, options);
}

export function analyzeDocument({
  file,
  documentType,
  language,
  visionProvider,
  onProgress,
  authToken,
}) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("document_type", documentType || "Medical Report");
  formData.append("language", language || "en");
  if (visionProvider) {
    formData.append("vision_provider", visionProvider);
  }
  return uploadMultipartWithProgress("/api/analyze/auto", formData, {
    onProgress,
    authToken,
  });
}

export function analyzeMedicalDrawing({
  file,
  language = "en",
  visionProvider,
  onProgress,
  authToken,
}) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("language", language);
  if (visionProvider) formData.append("vision_provider", visionProvider);
  return uploadMultipartWithProgress("/api/analyze/drawing", formData, {
    onProgress,
    authToken,
    timeoutMs: 120000,
  });
}

export function analyzeDocuments({
  files,
  documentType,
  language,
  visionProvider,
  onProgress,
  authToken,
}) {
  const formData = new FormData();
  (files || []).forEach((file) => formData.append("files", file));
  formData.append("document_type", documentType || "Medical Report");
  formData.append("language", language || "en");
  if (visionProvider) formData.append("vision_provider", visionProvider);
  return uploadMultipartWithProgress("/api/analyze/batch", formData, {
    onProgress,
    authToken,
  });
}

export function translateAnalysis(analysis, targetLanguage, visionProvider, authToken) {
  return requestJson("/api/translate", {
    method: "POST",
    body: {
      analysis,
      target_language: targetLanguage,
      vision_provider: visionProvider || null,
    },
    authToken,
    timeoutMs: 45000,
  });
}

export function translateUiStrings(strings, targetLanguage, visionProvider, authToken) {
  return requestJson("/api/translate-ui", {
    method: "POST",
    body: {
      strings,
      target_language: targetLanguage,
      vision_provider: visionProvider || null,
    },
    authToken,
    timeoutMs: 45000,
  });
}

export function askDocumentChat({
  analysisId,
  analysisContext,
  question,
  language = "en",
  visionProvider,
  authToken,
}) {
  return requestJson("/api/chat", {
    method: "POST",
    body: {
      analysis_id: analysisId || analysisContext?.analysis_id || null,
      analysis_context: analysisContext,
      question,
      language,
      vision_provider: visionProvider || null,
    },
    authToken,
    timeoutMs: 45000,
  });
}

export function explainDocumentByVoice({
  analysisContext,
  language = "en",
  documentFilter,
  visionProvider,
  authToken,
}) {
  return requestJson("/api/voice/explain", {
    method: "POST",
    body: {
      analysis_context: analysisContext,
      language,
      document_filter: documentFilter || null,
      vision_provider: visionProvider || null,
    },
    authToken,
    timeoutMs: 45000,
  });
}

export function explainSelectedMedicalItem({
  analysisContext,
  itemType,
  itemIndex,
  subValue,
  customText,
  sourceFilename,
  language = "en",
  visionProvider,
  authToken,
}) {
  return requestJson("/api/voice/explain-selected", {
    method: "POST",
    body: {
      analysis_context: analysisContext,
      item_type: itemType,
      item_index: itemIndex,
      sub_value: subValue || null,
      custom_text: customText || null,
      source_filename: sourceFilename || null,
      language,
      vision_provider: visionProvider || null,
    },
    authToken,
    timeoutMs: 45000,
  });
}

export function transcribeVoiceQuestion({ blob, language = "en", visionProvider, authToken }) {
  const formData = new FormData();
  formData.append("audio", blob, "voice-question.webm");
  formData.append("language", language);
  if (visionProvider) formData.append("vision_provider", visionProvider);

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getApiBaseUrl()}/api/voice/transcribe`, true);
    xhr.timeout = 45000;
    Object.entries(buildHeaders(authToken)).forEach(([name, value]) => {
      xhr.setRequestHeader(name, value);
    });
    xhr.onload = () => {
      let data;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = { detail: xhr.responseText };
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(parseErrorPayload(xhr.status, data, "Voice transcription failed."));
    };
    xhr.onerror = () => reject(new ApiError({
      status: 0,
      code: "network_error",
      message: "Cannot reach the FastAPI backend for voice transcription.",
    }));
    xhr.ontimeout = () => reject(new ApiError({
      status: 408,
      code: "timeout",
      message: "Voice transcription timed out.",
    }));
    xhr.send(formData);
  });
}

export function fetchHistory(authToken) {
  return requestJson("/api/history", { authToken });
}

export function fetchResultById(analysisId, authToken) {
  return requestJson(`/api/results/${encodeURIComponent(analysisId)}`, { authToken });
}

export function deleteDocumentRecord(analysisId, authToken) {
  return requestJson(`/api/documents/${encodeURIComponent(analysisId)}`, {
    method: "DELETE",
    authToken,
  });
}

export function fetchReminders(authToken) {
  return requestJson("/api/reminders", { authToken });
}

export function createReminder(payload, authToken) {
  return requestJson("/api/reminders", {
    method: "POST",
    body: payload,
    authToken,
    timeoutMs: 15000,
  });
}

export function setReminderEnabled(reminderId, enabled, authToken) {
  return requestJson(`/api/reminders/${encodeURIComponent(reminderId)}`, {
    method: "PATCH",
    body: { enabled },
    authToken,
  });
}

export function deleteReminder(reminderId, authToken) {
  return requestJson(`/api/reminders/${encodeURIComponent(reminderId)}`, {
    method: "DELETE",
    authToken,
  });
}

export function fetchNotifications({ category, authToken } = {}) {
  const query = category ? `?category=${encodeURIComponent(category)}` : "";
  return requestJson(`/api/notifications${query}`, { authToken });
}

export function markNotificationRead(notificationId, authToken) {
  return requestJson(
    notificationId
      ? `/api/notifications/${encodeURIComponent(notificationId)}/read`
      : "/api/notifications/read-all",
    { method: "POST", authToken }
  );
}

export function deleteNotification(notificationId, authToken) {
  return requestJson(`/api/notifications/${encodeURIComponent(notificationId)}`, {
    method: "DELETE",
    authToken,
  });
}

export function fetchPushConfig(authToken) {
  return requestJson("/api/push/config", { authToken });
}

export function savePushSubscription(subscription, authToken) {
  return requestJson("/api/push/subscriptions", {
    method: "POST",
    body: { subscription },
    authToken,
  });
}

export function removePushSubscriptions(authToken) {
  return requestJson("/api/push/subscriptions", {
    method: "DELETE",
    authToken,
  });
}
