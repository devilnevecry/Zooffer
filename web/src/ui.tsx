import type { ReactNode } from "react";
import { go } from "./navigation";
export function Icon({ name, size = 23 }: { name: string; size?: number }) {
  const d: Record<string, ReactNode> = {
    home: (
      <>
        <path d="M3 11L12 3l9 8v10H3Z" />
        <path d="M9 21v-7h6v7" />
      </>
    ),
    heart: <path d="M12 21 3 12C-1 7 5 1 12 7c7-6 13 0 9 5Z" />,
    chat: <path d="M3 4H21V18H10l-6 4V18H3Z" />,
    user: (
      <>
        <circle cx="12" cy="7" r="4" />
        <path d="M4 21v-3a8 8 0 0 1 16 0v3" />
      </>
    ),
    pin: (
      <>
        <path d="M12 22s8-7 8-14a8 8 0 1 0-16 0c0 7 8 14 8 14Z" />
        <circle cx="12" cy="9" r="3" />
      </>
    ),
    paw: (
      <>
        <ellipse cx="5" cy="8" rx="2" ry="3" />
        <ellipse cx="10" cy="5" rx="2" ry="3" />
        <ellipse cx="16" cy="5" rx="2" ry="3" />
        <ellipse cx="21" cy="10" rx="2" ry="3" />
        <path d="M6 18c0-5 12-5 12 0s-12 5-12 0Z" />
      </>
    ),
    arrow: <path d="M3 12H21M15 6l6 6-6 6" />,
    plus: <path d="M12 3v18M3 12h18" />,
    close: <path d="M5 5l14 14M19 5 5 19" />,
    menu: <path d="M4 6h16M4 12h16M4 18h16" />,
    star: <path d="m12 2 3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z" />,
    book: <path d="M6 3h12v19l-6-5-6 5Z" />,
    check: <path d="m4 12 6 6L21 5" />,
    search: (
      <>
        <circle cx="10" cy="10" r="7" />
        <path d="m15 15 6 6" />
      </>
    ),
  };
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {d[name] ?? d.paw}
    </svg>
  );
}
export function Mascot({ small = false }: { small?: boolean }) {
  return (
    <svg
      viewBox="0 0 610 385"
      className={small ? "mascot small" : "mascot"}
      aria-hidden="true"
    >
      <path
        d="M24 253Q121 188 192 244T363 210Q515 145 581 204M44 276Q194 345 319 274T588 247"
        fill="none"
        stroke="#f9d91c"
        strokeWidth="19"
        strokeLinecap="round"
      />
      <path
        d="M42 140Q78 70 130 129L160 173Q230 155 245 207C254 223 244 245 231 252L191 261Q205 283 216 309H91L85 240Q31 219 42 140Z"
        fill="#181817"
      />
      <path
        d="M91 148Q26 100 29 175Q34 207 67 213"
        fill="#181817"
        stroke="#f4f3ef"
        strokeWidth="3"
      />
      <path
        d="M104 205Q128 190 150 202"
        fill="none"
        stroke="#f4f3ef"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <ellipse
        cx="150"
        cy="198"
        rx="9"
        ry="15"
        fill="#f4f3ef"
        transform="rotate(-12 150 198)"
      />
      <path
        d="M214 229Q229 234 239 228M95 266Q135 287 178 267"
        fill="none"
        stroke="#f4f3ef"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M91 288Q28 297 22 248"
        fill="none"
        stroke="#181817"
        strokeWidth="17"
        strokeLinecap="round"
      />
      <path
        d="M320 207L305 109Q304 98 316 104L376 154Q403 147 432 157L487 90Q494 85 497 100L507 205Q541 233 510 281L502 325H333Q285 275 320 207Z"
        fill="#181817"
      />
      <ellipse
        cx="365"
        cy="210"
        rx="19"
        ry="25"
        transform="rotate(-12 365 210)"
        fill="#f4f3ef"
      />
      <ellipse
        cx="451"
        cy="209"
        rx="19"
        ry="25"
        transform="rotate(9 451 209)"
        fill="#f4f3ef"
      />
      <ellipse cx="370" cy="214" rx="10" ry="17" fill="#181817" />
      <ellipse cx="447" cy="214" rx="10" ry="17" fill="#181817" />
      <path
        d="M401 249q12 11 23-1M320 239l-36-8m39 23-40 3m221-17 37-10m-36 25 38 3"
        fill="none"
        stroke="#f4f3ef"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M495 308Q585 320 563 243"
        fill="none"
        stroke="#181817"
        strokeWidth="19"
        strokeLinecap="round"
      />
      <path
        d="M252 75c-23-27-61 1-35 32l35 33 35-33c25-31-13-59-35-32Z"
        fill="#f9d91c"
        stroke="#181817"
        strokeWidth="3"
      />
      <path
        d="m544 79 9 22 24-4-17 18 9 24-23-13-23 13 8-24-16-18 23 4Z"
        fill="#dcd3f3"
        stroke="#181817"
        strokeWidth="2"
      />
      <path
        d="M119 52l-2 30M80 72l21 16M379 51l11 36"
        stroke="#181817"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
export function A({
  to,
  children,
  cls = "",
}: {
  to: string;
  children: ReactNode;
  cls?: string;
}) {
  return (
    <a
      href={to}
      className={cls}
      onClick={(e) => {
        if (!e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) {
          e.preventDefault();
          go(to);
        }
      }}
    >
      {children}
    </a>
  );
}
export function Logo() {
  return (
    <A to="/" cls="logo">
      <img src="/logo.svg" alt="" />
      <b>
        zooffer<span>.</span>
      </b>
    </A>
  );
}
export function Empty({
  title = "Пока здесь пусто",
  detail = "Новые записи появятся здесь.",
  action,
}: {
  title?: string;
  detail?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <Mascot small />
      <h2>{title}</h2>
      <p>{detail}</p>
      {action}
    </div>
  );
}
export function Err({
  error,
  onRetry,
}: {
  error: string;
  onRetry?: () => void;
}) {
  return (
    <div className="error" role="alert">
      {error}
      {onRetry && <button onClick={onRetry}>Повторить</button>}
    </div>
  );
}
export function Btn({
  children,
  onClick,
  kind = "",
  disabled = false,
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  kind?: string;
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  return (
    <button
      type={type}
      className={"btn " + kind}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
export function Field({
  label,
  name,
  type = "text",
  required = true,
  placeholder = "",
  value,
}: {
  label: string;
  name: string;
  type?: string;
  required?: boolean;
  placeholder?: string;
  value?: string | number;
}) {
  return (
    <label className="field">
      {label}
      <input
        name={name}
        type={type}
        required={required}
        placeholder={placeholder}
        defaultValue={value}
      />
    </label>
  );
}
export function Area({
  label,
  name,
  required = true,
  value,
}: {
  label: string;
  name: string;
  required?: boolean;
  value?: string;
}) {
  return (
    <label className="field">
      {label}
      <textarea
        name={name}
        required={required}
        defaultValue={value}
        rows={4}
        maxLength={4000}
      />
    </label>
  );
}
export function Select({
  label,
  name,
  options,
  value,
}: {
  label: string;
  name: string;
  options: [string, string][];
  value?: string;
}) {
  return (
    <label className="field">
      {label}
      <select name={name} defaultValue={value}>
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Check({
  label,
  name,
  required = false,
  value = false,
}: {
  label: string;
  name: string;
  required?: boolean;
  value?: boolean;
}) {
  return (
    <label className="check">
      <input
        type="checkbox"
        name={name}
        required={required}
        defaultChecked={value}
      />
      <span>{label}</span>
    </label>
  );
}
export function Data<T>({
  state,
  children,
}: {
  state: {
    loading: boolean;
    error: string;
    data: T | null;
    reload: () => void;
  };
  children: (d: T) => ReactNode;
}) {
  return state.loading ? (
    <div className="loading" role="status">
      <span /> Загружаем…
    </div>
  ) : state.error ? (
    <Err error={state.error} onRetry={state.reload} />
  ) : state.data !== null ? (
    children(state.data)
  ) : null;
}
export function PageHead({
  kicker,
  title,
  desc,
  action,
}: {
  kicker: string;
  title: string;
  desc?: string;
  action?: ReactNode;
}) {
  return (
    <header className="page-head">
      <div>
        <span className="kicker">{kicker}</span>
        <h1>{title}</h1>
        {desc && <p>{desc}</p>}
      </div>
      {action}
    </header>
  );
}
