export default function TypingIndicator() {
  return (
    <div className="flex items-center gap-2.5 py-1" role="status" aria-label="Archon is thinking">
      <div className="flex items-center gap-1">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="think-dot block h-1.5 w-1.5 rounded-full bg-gold"
            style={{ animationDelay: `${i * 0.18}s` }}
          />
        ))}
      </div>
      <span className="text-[13px] text-mute">Thinking</span>
    </div>
  )
}
