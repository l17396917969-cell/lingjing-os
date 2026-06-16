import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { DiscoveryLine } from '@/types/discovery';

interface TypewriterTextProps {
  lines: DiscoveryLine[];
  onComplete: () => void;
  onLineReached?: (lineIndex: number) => void;
}

export const TypewriterText: React.FC<TypewriterTextProps> = ({
  lines,
  onComplete,
  onLineReached,
}) => {
  const [currentLineIndex, setCurrentLineIndex] = useState(0);
  const [currentCharIndex, setCurrentCharIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const lastNotifiedLine = useRef(-1);

  // Notify parent when a new line starts being typed
  useEffect(() => {
    if (currentLineIndex > lastNotifiedLine.current && currentLineIndex < lines.length) {
      lastNotifiedLine.current = currentLineIndex;
      onLineReached?.(currentLineIndex);
    }
  }, [currentLineIndex, lines.length, onLineReached]);

  useEffect(() => {
    if (currentLineIndex >= lines.length) {
      const timeout = setTimeout(() => {
        onComplete();
      }, 1000);
      return () => clearTimeout(timeout);
    }

    const currentLine = lines[currentLineIndex];

    if (currentCharIndex < currentLine.text.length) {
      const speed = currentLine.type === 'cypher' ? 25 : 40;
      const timeout = setTimeout(() => {
        setCurrentCharIndex((prev) => prev + 1);
      }, speed);
      return () => clearTimeout(timeout);
    } else {
      const timeout = setTimeout(() => {
        setCurrentLineIndex((prev) => prev + 1);
        setCurrentCharIndex(0);
      }, 400);
      return () => clearTimeout(timeout);
    }
  }, [currentLineIndex, currentCharIndex, lines, onComplete]);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [currentLineIndex, currentCharIndex]);

  const getLineStyle = (type: DiscoveryLine['type']) => {
    switch (type) {
      case 'info':
        return 'text-slate-500';
      case 'analysis':
        return 'text-[#0066CC]';
      case 'discovery':
        return 'text-[#D97706] font-bold';
      case 'cypher':
        return 'text-[#00A383] font-mono bg-[rgba(0,163,131,0.1)] px-2 py-1 rounded';
      default:
        return 'text-slate-500';
    }
  };

  const getLinePrefix = (type: DiscoveryLine['type']) => {
    switch (type) {
      case 'info':
        return '> ';
      case 'analysis':
        return '[ANALYSIS] ';
      case 'discovery':
        return '⚡ ';
      case 'cypher':
        return 'CYPHER> ';
      default:
        return '> ';
    }
  };

  return (
    <div className="flex flex-col gap-2 font-mono text-sm">
      {lines.slice(0, currentLineIndex).map((line, index) => (
        <div key={index} className={getLineStyle(line.type)}>
          <span>{getLinePrefix(line.type)}</span>
          <span>{line.text}</span>
        </div>
      ))}

      {currentLineIndex < lines.length && (
        <div className={getLineStyle(lines[currentLineIndex].type)}>
          <span>{getLinePrefix(lines[currentLineIndex].type)}</span>
          <span>{lines[currentLineIndex].text.substring(0, currentCharIndex)}</span>
          <motion.span
            animate={{ opacity: [1, 0] }}
            transition={{ repeat: Infinity, duration: 0.8 }}
            className="inline-block ml-1"
          >
            ▊
          </motion.span>
        </div>
      )}
      <div ref={containerRef} />
    </div>
  );
};
