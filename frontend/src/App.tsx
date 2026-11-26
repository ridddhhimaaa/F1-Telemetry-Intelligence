import React, { useState, useEffect } from 'react';
import { api } from './api';
import { HealthStatus } from './types';
import { Header } from './components/Header';
import { Sidebar, TabType } from './components/Sidebar';
import { RaceOverview } from './pages/RaceOverview';
import { DriverIntelligence } from './pages/DriverIntelligence';
import { TelemetryExplorer } from './pages/TelemetryExplorer';
import { SqlAnalytics } from './pages/SqlAnalytics';
import { SparkAnalytics } from './pages/SparkAnalytics';
import { StreamingIntelligence } from './pages/StreamingIntelligence';
import { MlIntelligence } from './pages/MlIntelligence';

export default function App() {
  const [activeTab, setActiveTab] = useState<TabType>('race');
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    async function checkHealth() {
      try {
        const data = await api.getHealth();
        setHealth(data);
      } catch (err) {
        console.error('Failed to connect to backend health check', err);
        setHealth({
          status: 'degraded',
          database_connected: false,
          kafka_connected: false,
          version: '10.0.0',
          timestamp: new Date().toISOString(),
        });
      }
    }
    checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, []);

  const renderActiveModule = () => {
    switch (activeTab) {
      case 'race':
        return <RaceOverview />;
      case 'drivers':
        return <DriverIntelligence />;
      case 'telemetry':
        return <TelemetryExplorer />;
      case 'sql':
        return <SqlAnalytics />;
      case 'spark':
        return <SparkAnalytics />;
      case 'streaming':
        return <StreamingIntelligence />;
      case 'ml':
        return <MlIntelligence />;
      default:
        return <RaceOverview />;
    }
  };

  return (
    <div className="flex min-h-screen bg-[#0b0e14] text-slate-100">
      {/* Sidebar Navigation */}
      <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <Header health={health} />

        <main className="flex-1 p-6 overflow-y-auto">
          <div className="max-w-7xl mx-auto">
            {renderActiveModule()}
          </div>
        </main>
      </div>
    </div>
  );
}
