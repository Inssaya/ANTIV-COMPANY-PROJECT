// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icon, type IconName } from "./icons";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "danger-outline";
export type ButtonSize = "sm" | "md";

interface ButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "className"> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: IconName;
  /** Icon-only button — pass `title`/`aria-label` for its accessible name. */
  iconOnly?: boolean;
  block?: boolean;
  children?: ReactNode;
}

/**
 * The only button in the app.
 *   primary = solid brand · secondary = white + border · ghost = transparent
 *   danger  = solid red (deliberate confirmations)
 *   danger-outline = low-emphasis destructive (table rows)
 * Every page uses exactly one `primary` action.
 */
export default function Button({
  variant = "secondary",
  size = "md",
  icon,
  iconOnly = false,
  block = false,
  type = "button",
  children,
  ...rest
}: ButtonProps) {
  const cls = [
    "btn",
    `btn-${variant}`,
    size === "sm" && "btn-sm",
    iconOnly && "btn-icon",
    block && "btn-block",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button type={type} className={cls} {...rest}>
      {icon && <Icon name={icon} size={size === "sm" ? 16 : 18} />}
      {!iconOnly && children}
    </button>
  );
}
