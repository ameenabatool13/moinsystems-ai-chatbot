import { forwardRef, useState, type KeyboardEvent } from "react";

interface Props {
  disabled: boolean;
  busy: boolean;
  blockedSeconds: number;
  maxChars: number;
  onSend: (text: string) => void;
}

export const Composer = forwardRef<HTMLTextAreaElement, Props>(function Composer(
  { disabled, busy, blockedSeconds, maxChars, onSend },
  ref,
) {
  const [text, setText] = useState("");
  const blocked = blockedSeconds > 0;
  const canSend = !disabled && !busy && !blocked && text.trim().length > 0;

  const submit = () => {
    if (!canSend) return;
    onSend(text);
    setText("");
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <form
      className="mc-composer"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <label className="mc-sr" htmlFor="mc-input">
        Message to the assistant
      </label>
      <textarea
        id="mc-input"
        ref={ref}
        className="mc-input"
        rows={1}
        maxLength={maxChars}
        value={text}
        placeholder="Type your message"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
      />
      <button type="submit" className="mc-send" disabled={!canSend}>
        {blocked ? `Wait ${blockedSeconds}s` : busy ? "Sending" : "Send"}
      </button>
      {text.length > maxChars * 0.85 && (
        <p className="mc-count" aria-live="polite">
          {maxChars - text.length} characters left
        </p>
      )}
    </form>
  );
});
