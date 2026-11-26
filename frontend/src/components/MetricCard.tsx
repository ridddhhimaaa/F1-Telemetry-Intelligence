import React from 'react';

interface MetricCardProps {
  title: string;
  value: string | number;
  subValue?: string;
  icon?: React.ReactNode;
  accentColor?: 'red' | 'cyan' | 'gold' | 'green' | 'default';
}

export const MetricCard: React.FC<MetricCardProps> = ({
  title,
  value,
  subValue,
  icon,
  accentColor = 'default',
}) => {
  const accentClasses = {
    red: 'border-l-4 border-l-[#ff1801]',
    cyan: 'border-l-4 border-l-[#00f0ff]',
    gold: 'border-l-4 border-l-[#ffd700]',
    green: 'border-l-4 border-l-[#00e676]',
    default: 'border-l-4 border-l-slate-600',
  };

  return (
    <div className={`p-4 bg-[#151a23] rounded-lg border border-[#263040] ${accentClasses[accentColor]} shadow-md hover:bg-[#1a212d] transition-all`}>
      <div className="flex items-center justify-between text-slate-400 mb-1.5">
        <span className="text-xs font-mono uppercase tracking-wider font-semibold">{title}</span>
        {icon && <div className="text-slate-400">{icon}</div>}
      </div>
      <div className="text-2xl font-bold font-mono tracking-tight text-white">
        {value}
      </div>
      {subValue && (
        <div className="text-xs text-slate-400 mt-1 font-mono">
          {subValue}
        </div>
      )}
    </div>
  );
};
