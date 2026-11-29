import type { MealPhoto } from "@/lib/mealPhoto";
import { useId } from "react";

function CameraIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
      <path
        d="M4 8h3l1.5-2.5h7L17 8h3v11H4z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="13" r="3.5" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

/**
 * The camera button for a meal photo (AGT-3). A file input that takes images
 * but sets no `capture`, so a Home Screen app on iPhone offers Take Photo and
 * the Photo Library, and a desktop browser opens its file picker.
 */
export function PhotoButton({
  onPhoto,
  disabled = false,
}: {
  onPhoto: (file: File) => void;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={`relative grid size-11 shrink-0 cursor-pointer place-items-center rounded-2xl border border-edge bg-card text-pine-strong has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine [@media(hover:hover)]:hover:border-pine ${
        disabled ? "pointer-events-none opacity-50" : ""
      }`}
    >
      <CameraIcon />
      <span className="sr-only">Add a photo of a meal</span>
      <input
        id={id}
        type="file"
        accept="image/*"
        disabled={disabled}
        // Over the whole button, unseen, so the input itself is the 44-point target.
        className="absolute -inset-px size-11 cursor-pointer opacity-0"
        onChange={(event) => {
          const file = event.target.files?.[0];
          // Cleared, so choosing the same photo again still fires.
          event.target.value = "";
          if (file) onPhoto(file);
        }}
      />
    </label>
  );
}

/** The attached photo above the composer, with what happens to it. */
export function AttachedPhoto({
  photo,
  carried,
  onRemove,
  disabled,
}: {
  photo: MealPhoto;
  /** Kept from the Turn that asked a question, to send again with the answer. */
  carried: boolean;
  onRemove: () => void;
  disabled: boolean;
}) {
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-pine-soft py-1.5 pr-1 pl-1.5 text-sm">
      <img
        src={photo.previewUrl}
        alt="Your meal"
        className="size-11 shrink-0 rounded-xl object-cover"
      />
      <p className="min-w-0 flex-1 text-xs text-pine-strong">
        <span className="block font-semibold">
          {carried ? "Sent again with your answer" : "Meal photo"}
        </span>
        Used for the estimate, then not kept.
      </p>
      <button
        type="button"
        onClick={onRemove}
        disabled={disabled}
        className="inline-flex min-h-11 shrink-0 items-center rounded-2xl px-3 text-xs font-semibold text-pine-strong disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine/10"
      >
        Remove<span className="sr-only"> photo</span>
      </button>
    </div>
  );
}
