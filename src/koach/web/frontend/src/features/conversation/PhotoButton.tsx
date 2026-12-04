import type { MealPhoto } from "@/lib/mealPhoto";
import { Icon } from "@/ui";
import { useId } from "react";
import { MAX_PHOTOS } from "./conversation";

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
 * The camera button for photos of anything, up to four (T81). A file input
 * that takes images but sets no `capture`, so a Home Screen app on iPhone
 * offers Take Photo and the Photo Library, and a desktop browser opens its
 * file picker.
 */
export function PhotoButton({
  onPhotos,
  disabled = false,
  inset = false,
}: {
  onPhotos: (files: File[]) => void;
  disabled?: boolean;
  /** Inside the composer's box, so drawn without its own edge. */
  inset?: boolean;
}) {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={`relative grid size-11 shrink-0 cursor-pointer place-items-center rounded-2xl text-pine-strong has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine ${
        inset
          ? "[@media(hover:hover)]:hover:bg-cream"
          : "border border-edge bg-card [@media(hover:hover)]:hover:border-pine"
      } ${disabled ? "pointer-events-none opacity-50" : ""}`}
    >
      <CameraIcon />
      <span className="sr-only">Add photos</span>
      <input
        id={id}
        type="file"
        accept="image/*"
        multiple
        disabled={disabled}
        // Over the whole button, unseen, so the input itself is the 44-point target.
        className="absolute -inset-px size-11 cursor-pointer opacity-0"
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          // Cleared, so choosing the same photo again still fires.
          event.target.value = "";
          if (files.length) onPhotos(files);
        }}
      />
    </label>
  );
}

/** The attached photos above the composer, each with ×, and what happens to them. */
export function AttachedPhotos({
  photos,
  reading,
  carried,
  onRemove,
  disabled,
}: {
  photos: MealPhoto[];
  /** Previews of photos still being read, shown after the read ones. */
  reading: string[];
  /** Kept from the Turn that asked a question, to send again with the answer. */
  carried: boolean;
  onRemove: (photo: MealPhoto) => void;
  disabled: boolean;
}) {
  const waiting = reading.slice(0, Math.max(0, MAX_PHOTOS - photos.length));
  const total = photos.length + waiting.length;
  return (
    <div className="space-y-1">
      <ul className="flex items-center gap-2" aria-label="Attached photos">
        {photos.map((photo, i) => (
          <li key={photo.previewUrl} className="relative size-14 shrink-0">
            <img
              src={photo.previewUrl}
              alt={`Attached ${i + 1} of ${total}`}
              className="size-14 rounded-xl object-cover ring-1 ring-line"
            />
            <button
              type="button"
              onClick={() => onRemove(photo)}
              disabled={disabled}
              aria-label={`Remove photo ${i + 1}`}
              // A 44 px target centred on the corner; tap-44 would make it
              // relative and drop it below the thumbnail, onto the line under it.
              className="absolute -top-3 -right-3 grid size-11 place-items-center disabled:opacity-50"
            >
              <span
                aria-hidden="true"
                className="grid size-5 place-items-center rounded-full bg-ink/70 text-card"
              >
                <Icon name="close" className="size-4" />
              </span>
            </button>
          </li>
        ))}
        {waiting.map((url, i) => (
          <li key={url} className="relative size-14 shrink-0" aria-busy="true">
            <img
              src={url}
              alt={`Attached ${photos.length + i + 1} of ${total}`}
              className="size-14 animate-pulse rounded-xl object-cover ring-1 ring-line"
            />
          </li>
        ))}
        <li className="text-xs text-faint">
          {carried ? "Sent again with your answer · " : ""}
          {total} of {MAX_PHOTOS}
        </li>
      </ul>
      <p className="px-1 text-xs text-faint">
        Koach reads photos for this reply and never keeps them.
      </p>
    </div>
  );
}
