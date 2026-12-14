import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

const base = {
  width: 20,
  height: 20,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export function PawIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="6.5" cy="10" r="2" />
      <circle cx="10.5" cy="6.5" r="2" />
      <circle cx="15" cy="6.8" r="2" />
      <circle cx="18" cy="10.5" r="1.8" />
      <path d="M12 12c-3 0-5.4 2-5.4 4.2 0 1.7 1.4 2.6 3 2.4 1-.1 1.6-.5 2.4-.5s1.4.4 2.4.5c1.6.2 3-.7 3-2.4C17.4 14 15 12 12 12Z" />
    </svg>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M13.1 4 18 2.5l-.5 6A7.5 7.5 0 1 1 13.1 4ZM16 16.5l5 5" />
    </svg>
  );
}

export function HeartIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 20.5C7 17 3 13.8 3 9.5a4.6 4.6 0 0 1 9-2L20 3l1 6.5c0 4.3-4 7.5-9 11Z" />
    </svg>
  );
}

export function ChatIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M20 15a2 2 0 0 1-2 2H8l-4 3V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2Z" />
    </svg>
  );
}

export function UserIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="8.5" r="3.5" />
      <path d="M5 20c.8-3.5 3.4-5 7-5s6.2 1.5 7 5" />
    </svg>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

export function ArrowIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

export function ShieldIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3l4 1.5 4-2 .5 8.5c0 5-3.5 8.5-8.5 10.5C7 19.5 3.5 16 3.5 11V6ZM8.5 12l2.5 2.5 4.5-5" />
    </svg>
  );
}

export function BellIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M18 9a6 6 0 0 0-12 0c0 5-2 6-2 6h16s-2-1-2-6Z" />
      <path d="M10 20a2 2 0 0 0 4 0" />
    </svg>
  );
}

export function UndoIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 7 4 12l5 5" />
      <path d="M4 12h9a6 6 0 0 1 6 6" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m6 6 12 12M18 6 6 18" />
    </svg>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m4 12 5 5L20 6" />
    </svg>
  );
}

export function SparkIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18" />
    </svg>
  );
}

export function PinIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" />
      <circle cx="12" cy="10" r="2.4" />
    </svg>
  );
}

export function TelegramIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m21 4-3.2 16-5.6-4.3L21 4Z" />
      <path d="m21 4-13 9.2L3 11l18-7Z" />
      <path d="m8 13.2.2 5.3 3-2.5" />
    </svg>
  );
}

export function ShareIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="18" cy="5.5" r="2.5" />
      <circle cx="6" cy="12" r="2.5" />
      <circle cx="18" cy="18.5" r="2.5" />
      <path d="m8.2 10.8 7.6-4M8.2 13.2l7.6 4" />
    </svg>
  );
}

export function FilterIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3 5h13l5-2.5-.5 5.5-6.5 5.5V19l-4 2v-7.5Z" />
    </svg>
  );
}

export function EyeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

export function ImageIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <circle cx="8.5" cy="9" r="1.5" />
      <path d="m4 17 5-5 4 4 2-2 5 5" />
    </svg>
  );
}

export function DocumentIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M6 2.8h8l4 4v14H6Z" />
      <path d="M14 3v4h4M9 12h6M9 16h6" />
    </svg>
  );
}

export function EditIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m4 20 4.2-1 10.6-10.6a2 2 0 0 0-2.8-2.8L5.4 16.2 4 20Z" />
      <path d="m14.5 7.5 2 2" />
    </svg>
  );
}

export function FlagIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 21V4" />
      <path d="M5 4h10.5l-1.8 4 1.8 4H5" />
    </svg>
  );
}

export function MatchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M10.5 20.5C6 17.5 2.5 14.5 2.5 10.5L3.5 4l7 4.5ZM13.5 8.5c2-2 3-3.5 5-3.5s3 2.5 3 5.500c0 4-3.500 7-8 10ZM12 2.5V5" />
    </svg>
  );
}

export function DiscoveryIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 10H4M2 14h2.5M10 13.5h5M13 11.5l2 2-2 2" />
      <path
        transform="rotate(8 13 13)"
        d="M8 6h7l4.5-2.5V19a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z"
      />
    </svg>
  );
}

export function DogIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 6.5C8.5 4.8 10 4 12 4s3.5.8 5 2.5V14c0 4-2.2 7-5 7s-5-3-5-7ZM7 6.5 3.5 8l-1 5.5c1 1.5 3 1.5 4.5 0M17 6.5 20.5 8l1 5.5c-1 1.5-3 1.5-4.5 0" />
      <circle cx="9.7" cy="11.5" r="1" fill="currentColor" stroke="none" />
      <circle cx="14.3" cy="11.5" r="1" fill="currentColor" stroke="none" />
      <circle cx="12" cy="16" r="1.3" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function CatIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 3l5 3.5a10 10 0 0 1 6 0L20 3v10c0 4.5-3.5 8-8 8s-8-3.5-8-8Z" />
      <circle cx="9" cy="12" r="1" fill="currentColor" stroke="none" />
      <circle cx="15" cy="12" r="1" fill="currentColor" stroke="none" />
      <circle cx="12" cy="16" r="1.1" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function BirdIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3 19l6-7V9.5c0-3 2-5 4.5-5L18 2.5 17.8 6c.8.8 1.2 1.8 1.2 3l2.5 1.5L19 12v1c0 4.5-3.5 8-8 8-3 0-5-.7-8-2ZM9 14.5c1.5 2 4.5 2 6 0" />
      <circle cx="14.5" cy="8.8" r="1" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function LostIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12.4 3.4 17 2l-.4 5.6a7 7 0 1 1-4.2-4.2ZM15 15l2.2 2.2M6.5 8.5c1.5 2 5.5 2 7 0" />
      <circle cx="19" cy="19" r="2.5" />
      <circle cx="10" cy="12.5" r="1.3" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function ShelterIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3 11l9-7.5 5 4.2 3.5-3L21 11v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM12 17.5c-2.2-1.5-3.5-2.6-3.5-4.2a1.8 1.8 0 0 1 3.5-.8 1.8 1.8 0 0 1 3.5.8c0 1.6-1.3 2.7-3.5 4.2Z" />
    </svg>
  );
}

export function VetIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 5h3l4.5-2.5-1 6.5H21v6h-6v6H9v-6H3V9h6Z" />
    </svg>
  );
}

export function SubscriptionIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 17.5 2.5 7 8 11l4-7 4 7 5.5-7-1 13.5ZM4 21h16" />
    </svg>
  );
}

export function PassIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M15.1 4.5 20.5 3l-.3 6.2a9 9 0 1 1-5.1-4.7ZM9 10l6 6M15 10l-6 6" />
    </svg>
  );
}

export function FavoritesIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M6 3.5h9.5L20 2l.5 5v12.5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-14a2 2 0 0 1 2-2ZM12 16.5c-2.5-1.7-4-3.1-4-5a2.1 2.1 0 0 1 4-1 2.1 2.1 0 0 1 4 1c0 1.9-1.5 3.3-4 5Z" />
    </svg>
  );
}

export function EyeOffIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12S6 6 12 6c1.5 0 2.8.4 4 1l3.5-2.5L19 9c1.6 1.5 2.5 3 2.5 3s-3.5 6-9.5 6-9.5-6-9.5-6ZM3.5 3.5l17 17" />
      <circle cx="12" cy="12" r="2.8" />
    </svg>
  );
}

export function AnimalProfileIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 2.5h10.5L20 1.8l.5 4.7V20a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4.500a2 2 0 0 1 2-2ZM8 6l2.5 1.5h3L16 6v4.500a4 4 0 0 1-8 0Z" />
      <circle cx="9.5" cy="17.5" r="0.9" fill="currentColor" stroke="none" />
      <circle cx="12" cy="16.7" r="0.9" fill="currentColor" stroke="none" />
      <circle cx="14.5" cy="17.5" r="0.9" fill="currentColor" stroke="none" />
      <circle cx="12" cy="19.3" r="1.3" fill="currentColor" stroke="none" />
    </svg>
  );
}
