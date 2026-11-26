import React from 'react';
import { Activity, Database, Radio, Flag, Calendar, Compass } from 'lucide-react';
import { HealthStatus } from '../types';

interface HeaderProps {
  health: HealthStatus | null;
}

export const Header: React.FC<HeaderProps> = ({ health }) => {
  return (
    <header className="h-16 border-b border-[#263040] bg-[#12161f] px-6 flex items-center justify-between sticky top-0 z-30">
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded bg-[#ff1801] flex items-center justify-center font-bold text-white text-lg tracking-tighter">
            F1
          </div>
          <div>
            <h1 className="text-base font-bold tracking-wide uppercase text-white flex items-center gap-2">
              Telemetry Intelligence
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#ff1801]/20 text-[#ff1801] border border-[#ff1801]/40">
                v1.0 UNIFIED
              </span>
            </h1>
            <p className="text-xs text-slate-400">Yas Marina Circuit • 2024 Abu Dhabi Grand Prix</p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {/* Event Meta Badges */}
        <div className="hidden lg:flex items-center gap-3 border-r border-[#263040] pr-4 text-xs font-mono text-slate-300">
          <span className="flex items-center gap-1.5 bg-[#1a212d] px-2.5 py-1 rounded border border-[#263040]">
            <Calendar className="w-3.5 h-3.5 text-[#ff1801]" />
            2024 Rd 24
          </span>
          <span className="flex items-center gap-1.5 bg-[#1a212d] px-2.5 py-1 rounded border border-[#263040]">
            <Compass className="w-3.5 h-3.5 text-[#00f0ff]" />
            5.281 km Circuit
          </span>
          <span className="flex items-center gap-1.5 bg-[#1a212d] px-2.5 py-1 rounded border border-[#263040]">
            <Flag className="w-3.5 h-3.5 text-[#ffd700]" />
            Laps 1-5 Analyzed
          </span>
        </div>

        {/* Database Status */}
        <div className="flex items-center gap-2 text-xs font-mono bg-[#1a212d] px-3 py-1.5 rounded border border-[#263040]">
          <Database className={`w-3.5 h-3.5 ${health?.database_connected ? 'text-[#00e676]' : 'text-rose-500'}`} />
          <span className="text-slate-400">PostgreSQL:</span>
          <span className={health?.database_connected ? 'text-[#00e676] font-semibold' : 'text-rose-500'}>
            {health?.database_connected ? '5432' : 'OFFLINE'}
          </span>
        </div>

        {/* Kafka Broker Status */}
        <div className="flex items-center gap-2 text-xs font-mono bg-[#1a212d] px-3 py-1.5 rounded border border-[#263040]">
          <Radio className={`w-3.5 h-3.5 ${health?.kafka_connected ? 'text-[#00f0ff]' : 'text-amber-500'}`} />
          <span className="text-slate-400">Kafka KRaft:</span>
          <span className={health?.kafka_connected ? 'text-[#00f0ff] font-semibold' : 'text-amber-500'}>
            {health?.kafka_connected ? '9092' : 'STANDBY'}
          </span>
        </div>
      </div>
    </header>
  );
};
