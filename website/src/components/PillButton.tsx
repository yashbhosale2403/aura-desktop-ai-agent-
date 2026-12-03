import React from 'react';
import { ArrowRight } from 'lucide-react';

interface PillButtonProps {
  variant?: 'primary' | 'outline';
  href?: string;
  target?: string;
  rel?: string;
  onClick?: (e: React.MouseEvent) => void;
  children: React.ReactNode;
  className?: string;
  showArrow?: boolean;
}

export const PillButton: React.FC<PillButtonProps> = ({
  variant = 'primary',
  href,
  target,
  rel,
  onClick,
  children,
  className = '',
  showArrow = true,
}) => {
  const classes = `pill-btn pill-btn--${variant} ${className}`.trim();

  const content = (
    <>
      <span>{children}</span>
      {showArrow && (
        <span className="pill-btn__arrow" aria-hidden="true">
          <ArrowRight size={16} strokeWidth={1.75} />
        </span>
      )}
    </>
  );

  if (href) {
    return (
      <a className={classes} href={href} target={target} rel={rel} onClick={onClick}>
        {content}
      </a>
    );
  }

  return (
    <button type="button" className={classes} onClick={onClick}>
      {content}
    </button>
  );
};
