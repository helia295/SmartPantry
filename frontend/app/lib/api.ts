type ApiValidationErrorDetail = {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
};

function formatApiError(body: unknown): string {
  if (!body || typeof body !== "object") return "Request failed";

  const record = body as Record<string, unknown>;
  if (typeof record.message === "string" && record.message.trim()) {
    return record.message;
  }
  if (typeof record.detail === "string" && record.detail.trim()) {
    return record.detail;
  }
  if (Array.isArray(record.detail)) {
    const messages = record.detail
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const detail = item as ApiValidationErrorDetail;
        const location = Array.isArray(detail.loc) ? detail.loc.slice(1).join(" ") : "";
        const message = detail.msg?.trim();
        if (!message) return null;
        return location ? `${location}: ${message}` : message;
      })
      .filter((value): value is string => Boolean(value));
    if (messages.length > 0) {
      return messages.join(". ");
    }
  }
  return "Please review your input and try again.";
}

export async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return formatApiError(body);
  } catch {
    return `Request failed (${res.status})`;
  }
}
