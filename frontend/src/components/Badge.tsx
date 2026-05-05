import type { ReactNode } from 'react';

interface BadgeProps {
  children: ReactNode;
  color?: 'default' | 'blue' | 'red' | 'green' | 'yellow' | 'white';
  size?: 'sm' | 'md';
  className?: string;
}

const colorMap = {
  default: 'bg-slate-800 text-slate-400 border-slate-700',
  blue: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
  red: 'bg-red-500/10 text-red-400 border-red-500/20',
  green: 'bg-green-500/10 text-green-400 border-green-500/20',
  yellow: 'bg-yellow-500/10 text-yellow-400 border-yellow-500/20',
  white: 'bg-white/10 text-white border-white/20',
};

const sizeMap = {
  sm: 'px-2 py-0.5 text-xs',
  md: 'px-2.5 py-1 text-xs',
};

export function Badge({ children, color = 'default', size = 'sm', className = '' }: BadgeProps) {
  return (
    <span className={`inline-flex items-center rounded-full font-bold border ${colorMap[color]} ${sizeMap[size]} ${className}`}>
      {children}
    </span>
  );
}
