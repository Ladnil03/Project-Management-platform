export function Brand() {
  return (
    <div className="flex items-center gap-2.5 text-[16px] tracking-tight font-semibold">
      <img src="/mark.svg" alt="" width={28} height={28} />
      Project Management
    </div>
  );
}

export function Avatar({ name }: { name: string }) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("");
  return (
    <span
      aria-hidden="true"
      className="inline-grid place-items-center size-8 shrink-0 rounded-full bg-tint/50 text-xs font-semibold uppercase"
    >
      {initials}
    </span>
  );
}
