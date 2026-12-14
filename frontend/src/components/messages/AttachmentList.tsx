import { FileText } from "lucide-react";
import { API_BASE } from "@/lib/api";
import { formatFileSize } from "@/lib/format";
import type { Attachment } from "@/types";

/** Image previews + download chips for message attachments. */
export function AttachmentList({ attachments }: { attachments: Attachment[] }) {
  if (attachments.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-2">
      {attachments.map((att) => {
        const href = `${API_BASE}${att.url}`;
        return att.is_image ? (
          <a key={att.id} href={href} target="_blank" rel="noreferrer" title={att.filename}>
            <img
              src={href}
              alt={att.filename}
              loading="lazy"
              className="max-h-64 max-w-xs rounded-md border object-contain"
            />
          </a>
        ) : (
          <a
            key={att.id}
            href={href}
            target="_blank"
            rel="noreferrer"
            download={att.filename}
            className="flex items-center gap-2 rounded-md border bg-background px-3 py-2 text-sm hover:bg-muted"
          >
            <FileText className="h-5 w-5 text-muted-foreground" />
            <span className="max-w-[220px] truncate font-medium">{att.filename}</span>
            <span className="text-xs text-muted-foreground">{formatFileSize(att.size)}</span>
          </a>
        );
      })}
    </div>
  );
}
