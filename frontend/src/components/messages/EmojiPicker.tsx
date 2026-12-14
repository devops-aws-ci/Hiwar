import type { ReactNode } from "react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export const QUICK_EMOJIS = [
  "👍", "❤️", "😂", "🎉", "🙏", "👀", "✅", "🔥",
  "😄", "🙂", "😅", "🤔", "😢", "😮", "👏", "🙌",
  "💯", "🚀", "⚠️", "❌", "👌", "💪", "☕", "🎯",
];

/** Compact emoji grid (frequent reactions), opened from `trigger`. */
export function EmojiPicker({
  trigger,
  onSelect,
}: {
  trigger: ReactNode;
  onSelect: (emoji: string) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="grid w-64 grid-cols-8 gap-0.5 p-2">
        {QUICK_EMOJIS.map((emoji) => (
          <DropdownMenuItem
            key={emoji}
            className="flex h-7 w-7 justify-center p-0 text-lg"
            onSelect={() => onSelect(emoji)}
          >
            {emoji}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
