import type { ReactNode } from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
  /** 顶部强调色条颜色，默认蓝色 */
  accent?: 'blue' | 'cyan' | 'slate' | 'none';
  padding?: boolean;
  hover?: boolean;
}

const accentMap = {
  blue: 'bg-blue-500',
  cyan: 'bg-cyan-500',
  slate: 'bg-slate-600',
  none: '',
};

export function Card({ children, className = '', accent = 'blue', padding = true, hover = false }: CardProps) {
  return (
    <div
      className={`relative rounded-2xl border border-white/10 bg-slate-900/60 backdrop-blur-xl shadow-lg shadow-black/30 overflow-hidden ${
        hover ? 'hover:shadow-xl hover:shadow-blue-500/5 transition-all' : ''
      } ${padding ? 'p-5 sm:p-6' : ''} ${className}`}
    >
      {accent !== 'none' && (
        <div className={`absolute top-0 left-0 right-0 h-1 ${accentMap[accent]}`} />
      )}
      {children}
    </div>
  );
}
