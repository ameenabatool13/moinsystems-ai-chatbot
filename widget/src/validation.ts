// Friendly client-side checks. The backend stays the authority (it re-validates
// everything); these only save a round trip and give instant inline feedback.

const PLACEHOLDER_EMAILS = new Set(["test@test.com", "asdf", "n/a", "none", "null"]);

export function validateEmail(value: string): string | null {
  const v = value.trim();
  if (!v) return "Enter your email address.";
  if (PLACEHOLDER_EMAILS.has(v.toLowerCase()) || !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) {
    return "That email doesn't look valid. Check it and try again.";
  }
  return null;
}

export function validatePhone(value: string): string | null {
  const v = value.trim();
  if (!v) return "Enter a contact number.";
  const digits = v.replace(/\D/g, "");
  if (!/^[\d\s()+\-.]+$/.test(v) || digits.length < 7 || digits.length > 15) {
    return "That number doesn't look valid. Include the country code if outside Pakistan.";
  }
  return null;
}

export function validateName(value: string): string | null {
  const v = value.trim();
  if (!v) return "Enter your full name.";
  if (v.length < 2 || /\d/.test(v)) return "Enter your full name, using letters only.";
  return null;
}

export const FIELD_ERRORS: Record<string, string> = {
  full_name: "Enter your full name, using letters only.",
  email: "That email doesn't look valid. Check it and try again.",
  contact_number: "That number doesn't look valid. Include the country code if outside Pakistan.",
};
