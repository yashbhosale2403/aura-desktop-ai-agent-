import React from 'react';

interface SplitTextProps {
  /** Use "\n" for line breaks and *word* for gradient serif accents. */
  text: string;
  as?: 'h1' | 'h2' | 'h3' | 'p' | 'span';
  className?: string;
  delay?: number;
  /** When false the text is rendered but not auto-animated by useReveal. */
  auto?: boolean;
}

/** Splits text into lines → words → chars so GSAP can animate each glyph. */
export const SplitText: React.FC<SplitTextProps> = ({ text, as: Tag = 'h2', className = '', delay = 0, auto = true }) => {
  const plain = text.replace(/\*/g, '').replace(/\n/g, ' ');
  const lines = text.split('\n');

  return (
    <Tag
      className={`split ${className}`}
      aria-label={plain}
      data-split={auto ? '' : undefined}
      data-delay={delay || undefined}
    >
      {lines.map((line, li) => {
        const tokens = line.split(/(\*[^*]+\*)/g).filter(Boolean);
        return (
          <span className="split__line" aria-hidden="true" key={li}>
            {tokens.map((token, ti) => {
              const accent = token.startsWith('*') && token.endsWith('*');
              const words = (accent ? token.slice(1, -1) : token).split(/(\s+)/);
              return words.map((word, wi) => {
                if (!word) return null;
                if (/^\s+$/.test(word)) return <React.Fragment key={`${ti}-${wi}`}> </React.Fragment>;
                if (accent) {
                  return (
                    <span className="split__word" key={`${ti}-${wi}`}>
                      <span className="split__ch split__accent">{word}</span>
                    </span>
                  );
                }
                return (
                  <span className="split__word" key={`${ti}-${wi}`}>
                    {Array.from(word).map((ch, ci) => (
                      <span className="split__ch" key={ci}>
                        {ch}
                      </span>
                    ))}
                  </span>
                );
              });
            })}
          </span>
        );
      })}
    </Tag>
  );
};
