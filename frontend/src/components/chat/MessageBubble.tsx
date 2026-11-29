import { Fragment } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { Sparkles } from "lucide-react";
import type { ChatRecord } from "@/types/chat";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/AuthContext";
import { languageLabel } from "@/lib/chat-language";

interface Props {
  message: ChatRecord;
}

// Matches in-app paths (/surveys?survey=…) and absolute http(s) URLs. React
// escapes the non-matched text, so this is safe against injection.
// In-app paths are limited to real routes so prose like "and/or" or "24/7" is never linked.
const LINK_RE = /(https?:\/\/[^\s]+|(?<![\w/])\/(?:surveys|requests|rooms|employee|chat|tickets|knowledge-base)(?:[A-Za-z0-9/_\-?=&%.]*[A-Za-z0-9/_\-=&%])?)/g;

function renderWithLinks(text: string) {
  const parts = text.split(LINK_RE);
  return parts.map((part, i) => {
    if (i % 2 === 1) {
      if (/^https?:\/\//.test(part)) {
        return (
          <a key={i} href={part} target="_blank" rel="noreferrer" className="underline hover:opacity-80">
            {part}
          </a>
        );
      }
      return (
        <Link key={i} to={part} className="underline hover:opacity-80">
          {part}
        </Link>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export function MessageBubble({ message }: Props) {
  const { session } = useAuth();
  const isUser = message.role === "user";

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
      className={cn("flex gap-3 mb-4", isUser ? "justify-end" : "justify-start")}
    >
      {!isUser && (
        <div className="size-8 shrink-0 rounded-full bg-ink grid place-items-center text-primary-foreground border border-border">
          <Sparkles className="size-3.5 text-accent-glow" />
        </div>
      )}
      <div className={cn("max-w-[78%] space-y-2", isUser && "items-end flex flex-col")}>
        <div className={cn(
          "px-4 py-2.5 rounded-2xl text-sm leading-relaxed",
          isUser
            ? "bg-ink text-primary-foreground rounded-br-md"
            : "bg-secondary text-foreground rounded-bl-md"
        )}>
          {!isUser && message.text.length === 0 ? (
            <span className="flex items-center gap-1 py-1" aria-label="MARK is typing">
              {[0, 150, 300].map((delay) => (
                <span
                  key={delay}
                  className="size-1.5 rounded-full bg-foreground/40 animate-bounce"
                  style={{ animationDelay: `${delay}ms` }}
                />
              ))}
            </span>
          ) : (
            <span className="whitespace-pre-wrap">{renderWithLinks(message.text)}</span>
          )}
        </div>

        {!isUser && message.language && message.text.length > 0 ? (
          <span className="block text-[10px] uppercase tracking-wider text-muted-foreground px-1" data-testid="reply-language">
            Replied in {languageLabel(message.language)}
          </span>
        ) : null}

        {!isUser && message.advisor?.label && message.text.length > 0 ? (
          <span
            className="inline-flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground px-1"
            title={message.advisor.persona ? `${message.advisor.label} · ${message.advisor.persona}` : message.advisor.label}
          >
            <span className="size-1 rounded-full bg-accent" aria-hidden />
            {message.advisor.label}
          </span>
        ) : null}
      </div>
      {isUser && (
        <div className="size-8 shrink-0 rounded-full bg-teal-grad grid place-items-center text-primary-foreground text-[11px] font-medium" aria-hidden>
          {(session?.name || "You").split(" ").map((p) => p[0]).join("").slice(0, 2).toUpperCase()}
        </div>
      )}
    </motion.div>
  );
}
