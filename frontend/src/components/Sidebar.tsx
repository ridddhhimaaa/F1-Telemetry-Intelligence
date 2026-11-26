import React from 'react';
import {
  LayoutDashboard,
  Users,
  Activity,
  Database,
  Zap,
  Radio,
  BrainCircuit,
} from 'lucide-react';

export type TabType = 
  | 'race' 
  | 'drivers' 
  | 'telemetry' 
  | 'sql' 
  | 'spark' 
  | 'streaming' 
  | 'ml';

interface SidebarProps {
  activeTab: TabType;
  setActiveTab: (tab: TabType) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ activeTab, setActiveTab }) => {
  const menuItems = [
    { id: 'race', label: 'Race Overview', icon: LayoutDashboard, badge: 'M1' },
    { id: 'drivers', label: 'Driver Intelligence', icon: Users, badge: 'M2' },
    { id: 'telemetry', label: 'Telemetry Explorer', icon: Activity, badge: 'M3' },
    { id: 'sql', label: 'SQL Data Marts', icon: Database, badge: 'M4' },
    { id: 'spark', label: 'Apache Spark', icon: Zap, badge: 'M5' },
    { id: 'streaming', label: 'Kafka & Streaming', icon: Radio, badge: 'M6' },
    { id: 'ml', label: 'ML Readiness', icon: BrainCircuit, badge: 'M7' },
  ];

  return (
    <aside className="w-64 border-r border-[#263040] bg-[#12161f] flex flex-col justify-between p-3 select-none">
      <div className="space-y-1">
        <div className="px-3 py-2 text-[11px] font-mono uppercase tracking-wider text-slate-400 font-semibold">
          Analytics Navigation
        </div>
        {menuItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id as TabType)}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                isActive
                  ? 'bg-[#ff1801] text-white shadow-lg shadow-[#ff1801]/20 font-semibold'
                  : 'text-slate-300 hover:bg-[#1a212d] hover:text-white'
              }`}
            >
              <div className="flex items-center gap-3">
                <Icon className={`w-4 h-4 ${isActive ? 'text-white' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </div>
              <span
                className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                  isActive
                    ? 'bg-black/30 text-white'
                    : 'bg-[#1a212d] text-slate-400 border border-[#263040]'
                }`}
              >
                {item.badge}
              </span>
            </button>
          );
        })}
      </div>

      {/* Cohort Disclaimer Card */}
      <div className="p-3 bg-[#181e2b] rounded-lg border border-[#263040] text-xs space-y-1.5">
        <div className="font-semibold text-slate-200 flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-[#00f0ff]" />
          Comparative Cohort
        </div>
        <p className="text-[11px] text-slate-400 leading-relaxed">
          Driver rankings strictly evaluate <span className="text-[#ffd700] font-mono font-bold">COMPLETE_FLYING_LAP</span> (Laps 4-5) to prevent regime bias from Start and VSC laps.
        </p>
      </div>
    </aside>
  );
};
