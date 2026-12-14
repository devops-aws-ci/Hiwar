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
}: {
  user: Pick<User, "display_name" | "avatar_color" | "is_imported">;
  size?: keyof typeof SIZES;
  className?: string;
}) {
  return (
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
}
