import React, { useCallback, useEffect, useState } from 'react';

import { hpmoApi, subscribeBackendStatus } from './api/client';
import Layout from './components/Layout';
import AboutPage from './pages/AboutPage';
import AnalyticsPage from './pages/AnalyticsPage';
import DashboardPage from './pages/DashboardPage';
import HistoricalJobsPage from './pages/HistoricalJobsPage';
import RecommendPage from './pages/RecommendPage';
import ResultsPage from './pages/ResultsPage';

export default function App() {
  const [activePage, setActivePage] = useState('dashboard');
  const [health, setHealth] = useState(null);
  const [wakingUp, setWakingUp] = useState(false);
  const [latestRecommendation, setLatestRecommendation] = useState(null);

  const refreshHealth = useCallback(async () => {
    try {
      const res = await hpmoApi.getHealth();
      setHealth(res);
    } catch (_err) {
      setHealth({
        status: 'unreachable',
        chromadb_connected: false,
        collection_name: 'hpmo_jobs_pilot_1000',
        indexed_records: 0,
        dataset_available: false,
        dataset_records: 0,
        llm_provider: 'unknown',
        llm_model: 'unavailable',
        llm_configured: false,
        message: 'Backend server unreachable or waking up',
      });
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    return subscribeBackendStatus((state) => {
      setWakingUp(state.wakingUp);
    });
  }, [refreshHealth]);

  const handleRecommendationReady = (result) => {
    setLatestRecommendation(result);
    setActivePage('results');
  };

  const handleSelectRecommendation = async (recommendationId) => {
    try {
      const detail = await hpmoApi.getRecommendationDetail(recommendationId);
      setLatestRecommendation(detail);
      setActivePage('results');
    } catch (_err) {
      setActivePage('recommend');
    }
  };

  const renderPage = () => {
    switch (activePage) {
      case 'dashboard':
        return (
          <DashboardPage
            onNavigate={setActivePage}
            onSelectRecommendation={handleSelectRecommendation}
          />
        );
      case 'recommend':
        return <RecommendPage onRecommendationReady={handleRecommendationReady} />;
      case 'results':
        return (
          <ResultsPage
            recommendation={latestRecommendation}
            onBackToRecommend={() => setActivePage('recommend')}
          />
        );
      case 'jobs':
        return <HistoricalJobsPage />;
      case 'analytics':
        return <AnalyticsPage />;
      case 'about':
        return <AboutPage />;
      default:
        return (
          <DashboardPage
            onNavigate={setActivePage}
            onSelectRecommendation={handleSelectRecommendation}
          />
        );
    }
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      health={health}
      wakingUp={wakingUp}
      onRefreshHealth={refreshHealth}
    >
      {renderPage()}
    </Layout>
  );
}
