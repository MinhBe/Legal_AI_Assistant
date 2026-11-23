"use client";

/* Tệp đính kèm cục bộ của composer Khách (UI-003b4).
   - Chỉ nhận tệp theo `accept` của V5.5, tối đa 8 tệp mỗi lượt; không giới hạn byte.
   - Cùng một bộ lọc/giới hạn cho picker và kéo-thả.
   - Không upload, không ASR, không đọc nội dung tệp thành HTML, không ghi storage.
   - Audio phát bằng object URL cục bộ; URL được thu hồi khi gỡ, unmount hoặc reset. */

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

/** Nguyên văn `accept` của #fileInput trong HTML V5.5. */
export const ATTACHMENT_ACCEPT =
  ".pdf,.doc,.docx,.txt,.md,.mp3,.m4a,.wav,.ogg,.webm,.mp4,image/*,audio/*";

export const MAX_ATTACHMENTS = 8;

export const ATTACHMENTS_NOT_INTEGRATED = "Chưa tích hợp gửi tệp trong Chat.";
export const ATTACHMENTS_REMOVE_HINT = "Gỡ tệp (×) để gửi câu hỏi bằng văn bản.";
export const ATTACHMENT_LIMIT_NOTICE = `Tối đa ${MAX_ATTACHMENTS} tệp mỗi lần.`;
export const ATTACHMENT_TYPE_NOTICE =
  "Chỉ nhận PDF, DOC, DOCX, TXT, MD, ảnh, audio và MP4.";

const ALLOWED_EXTENSIONS = new Set([
  "pdf",
  "doc",
  "docx",
  "txt",
  "md",
  "mp3",
  "m4a",
  "wav",
  "ogg",
  "webm",
  "mp4",
]);

const AUDIO_EXTENSIONS = new Set(["mp3", "m4a", "wav", "ogg", "webm"]);

type FileLike = { name: string; type: string };

/* Chỉ coi là kéo tệp khi payload có mục "Files"; kéo chữ vào ô nhập vẫn theo mặc
   định của trình duyệt (không chặn drop để chữ vẫn được chèn). */
export function hasFilePayload(
  dt: { types: readonly string[] } | null | undefined,
): boolean {
  return !!dt && Array.from(dt.types).includes("Files");
}

function extensionOf(name: string): string {
  const match = /\.([^.\\/]+)$/.exec(name);
  return match ? match[1].toLowerCase() : "";
}

/** Audio nhận cả khi hệ điều hành trả MIME rỗng nhưng đuôi hợp lệ. */
export function isAttachmentAudio(file: FileLike): boolean {
  if ((file.type || "").toLowerCase().startsWith("audio/")) return true;
  return AUDIO_EXTENSIONS.has(extensionOf(file.name));
}

/* Trình duyệt lọc picker theo `accept`; tệp kéo-thả thì phải tự lọc cùng tiêu chí:
   MIME (ảnh/audio/MP4) hoặc đuôi trong danh sách. MIME lạ nhưng đuôi hợp lệ vẫn nhận. */
export function isAcceptedAttachment(file: FileLike): boolean {
  const type = (file.type || "").toLowerCase();
  if (type.startsWith("image/") || type.startsWith("audio/")) return true;
  if (type === "video/mp4") return true;
  return ALLOWED_EXTENSIONS.has(extensionOf(file.name));
}

export type AttachmentPlan<T extends FileLike> = {
  accepted: T[];
  rejected: number;
  limitReached: boolean;
};

/* Dùng chung cho cả hai đường vào. Kiểm tra trần trước từng tệp như `addFiles` của HTML:
   đã đủ 8 thì dừng và báo giới hạn; tệp sai loại bị bỏ nhưng không chiếm suất. */
export function planAttachmentAdd<T extends FileLike>(
  existingCount: number,
  incoming: readonly T[],
): AttachmentPlan<T> {
  const accepted: T[] = [];
  let rejected = 0;
  let limitReached = false;

  for (const file of incoming) {
    if (existingCount + accepted.length >= MAX_ATTACHMENTS) {
      limitReached = true;
      break;
    }
    if (!isAcceptedAttachment(file)) {
      rejected += 1;
      continue;
    }
    accepted.push(file);
  }

  return { accepted, rejected, limitReached };
}

export type ComposerAttachment = { id: number; file: File; url: string | null };

/* Trạng thái tệp sống trong phiên composer: đổi Chat ↔ Tra cứu giữ nguyên vì cùng
   component; rời hai màn (unmount) hoặc reset thì thu hồi URL và xóa danh sách. */
export function useComposerAttachments() {
  const [items, setItems] = useState<ComposerAttachment[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const itemsRef = useRef<ComposerAttachment[]>([]);
  const idRef = useRef(0);

  const commit = useCallback((next: ComposerAttachment[]) => {
    itemsRef.current = next;
    setItems(next);
  }, []);

  const release = useCallback((item: ComposerAttachment) => {
    if (item.url) URL.revokeObjectURL(item.url);
  }, []);

  const add = useCallback(
    (incoming: FileList | readonly File[] | null) => {
      if (!incoming || incoming.length === 0) return;
      const plan = planAttachmentAdd(itemsRef.current.length, Array.from(incoming));

      if (plan.limitReached) setNotice(ATTACHMENT_LIMIT_NOTICE);
      else if (plan.rejected > 0) setNotice(ATTACHMENT_TYPE_NOTICE);
      else setNotice(null);

      if (plan.accepted.length === 0) return;

      const created = plan.accepted.map((file) => {
        idRef.current += 1;
        return {
          id: idRef.current,
          file,
          url: isAttachmentAudio(file) ? URL.createObjectURL(file) : null,
        };
      });
      commit([...itemsRef.current, ...created]);
    },
    [commit],
  );

  const remove = useCallback(
    (id: number) => {
      const target = itemsRef.current.find((item) => item.id === id);
      if (target) release(target);
      commit(itemsRef.current.filter((item) => item.id !== id));
      setNotice(null);
    },
    [commit, release],
  );

  /* Rời màn chat/tra cứu hoặc reset (unmount): thu hồi URL còn sống, bỏ danh sách.
     Danh sách là state cục bộ nên unmount xóa luôn pill; bản nháp chữ do trang giữ. */
  useEffect(() => {
    return () => {
      itemsRef.current.forEach(release);
      itemsRef.current = [];
    };
  }, [release]);

  return { items, add, remove, notice, setNotice };
}

const FILE_PATHS = [
  "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z",
  "M14 2v6h6M8 12h8M8 16h8",
] as const;

const AUDIO_PATHS = [
  "M9 18V5l11-2v13",
  "M9 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
  "M20 16a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z",
] as const;

const X_PATHS = ["M18 6 6 18M6 6l12 12"] as const;

function PillIcon({ paths }: { paths: readonly string[] }) {
  return (
    <svg
      className="v55-icon"
      width={13}
      height={13}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.85"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths.map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}

export default function ComposerAttachments({
  items,
  onRemove,
  onFiles,
  inputRef,
}: {
  items: ComposerAttachment[];
  onRemove: (id: number) => void;
  onFiles: (files: FileList | null) => void;
  inputRef: RefObject<HTMLInputElement | null>;
}) {
  return (
    <>
      {/* Danh sách rỗng thì không dựng khung: composer không có tệp giữ đúng khoảng cách chuẩn. */}
      {items.length > 0 && (
        <div className="v55-files-preview">
          {items.map((item) => (
            <div className="v55-file-pill" key={item.id}>
              <PillIcon paths={isAttachmentAudio(item.file) ? AUDIO_PATHS : FILE_PATHS} />
              {/* Tên tệp chỉ là text (React tự escape), không xử lý thành HTML. */}
              <span title={item.file.name}>{item.file.name}</span>
              <button
                type="button"
                title="Xóa"
                aria-label={`Xóa ${item.file.name}`}
                onClick={() => onRemove(item.id)}
              >
                <PillIcon paths={X_PATHS} />
              </button>
              {item.url && (
                <audio
                  className="v55-file-player"
                  controls
                  preload="metadata"
                  src={item.url}
                  aria-label={`Nghe thử ${item.file.name}`}
                />
              )}
            </div>
          ))}
        </div>
      )}
      <input
        ref={inputRef}
        type="file"
        className="v55-file-input"
        multiple
        accept={ATTACHMENT_ACCEPT}
        onChange={(event) => {
          onFiles(event.currentTarget.files);
          // Xóa giá trị để chọn lại đúng tệp vừa gỡ vẫn phát change như HTML.
          event.currentTarget.value = "";
        }}
      />
    </>
  );
}
