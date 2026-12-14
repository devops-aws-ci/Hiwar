import { initials } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { User } from "@/types";

const SIZES = {
  xs: "h-5 w-5 text-[9px] rounded",
  sm: "h-7 w-7 text-xs rounded-md",
  md: "h-9 w-9 text-sm rounded-md",
  lg: "h-14 w-14 text-lg rounded-lg",
} as const;

/** Initials on the user's avatar color (no image upload yet). */
export function Avatar({
  user,
  size = "md",
  className,
  online,
}: {
  user: Pick<User, "display_name" | "avatar_color" | "is_imported">;
  size?: keyof typeof SIZES;
  className?: string;
  /** Presence dot: true = connected, false = away, undefined = no dot. */
  online?: boolean;
}) {
  const avatar = (
    <div
      className={cn(
        "flex shrink-0 select-none items-center justify-center font-semibold text-white",
        SIZES[size],
        user.is_imported && "opacity-80",
        className,
      )}
      style={{ backgroundColor: user.avatar_color }}
      aria-hidden
    >
      {initials(user.display_name)}
    </div>
  );
  if (online === undefined) return avatar;
  return (
    <span className="relative inline-flex shrink-0">
      {avatar}
      <span
        className={cn(
          "absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-sidebar",
          online ? "bg-emerald-500" : "bg-sidebar-muted",
        )}
        title={online ? "En ligne" : "Absent"}
      />
    </span>
  );
}
