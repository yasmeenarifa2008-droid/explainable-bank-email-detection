import { useCallback, useEffect, useState } from 'react';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import OverviewSection from './components/OverviewSection';
import EmailAnalyzerForm from './components/EmailAnalyzerForm';
import ResultPanel from './components/ResultPanel';
import HistoryTable from './components/HistoryTable';
import DetailDrawer from './components/DetailDrawer';
import AuthPage from './components/AuthPage';
import { INITIAL_MOCK_HISTORY } from './data/mockData';
import { analyzeEmail, checkHealth, fetchHistory } from './services/api';
import { clearSession, getStoredSession, startGuestSession } from './services/auth';

const EMPTY_FORM = {
  sender: '',
  subject: '',
  body: '',
};

export default function App() {
  const [user, setUser] = useState(() => getStoredSession());
  const [activeTab, setActiveTab] = useState('analyze');
  const [mobileOpen, setMobileOpen] = useState(false);

  const [apiStatus, setApiStatus] = useState('checking'); // checking | online | offline
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [activeSource, setActiveSource] = useState('rule_based_demo');

  const [history, setHistory] = useState(INITIAL_MOCK_HISTORY);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [selectedHistoryItem, setSelectedHistoryItem] = useState(null);

  const [formValues, setFormValues] = useState(EMPTY_FORM);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [lastAnalyzedInput, setLastAnalyzedInput] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState('');

  const syncWithBackend = useCallback(async () => {
    setCheckingHealth(true);
    setLoadingHistory(true);
    try {
      await checkHealth();
      setApiStatus('online');
      const liveHistory = await fetchHistory(50);
      if (Array.isArray(liveHistory)) {
        setHistory(liveHistory);
        if (liveHistory[0]?.prediction_source) {
          setActiveSource(liveHistory[0].prediction_source);
        }
      }
    } catch {
      setApiStatus('offline');
      setHistory((prev) => (prev.length > 0 ? prev : INITIAL_MOCK_HISTORY));
    } finally {
      setCheckingHealth(false);
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    syncWithBackend();
  }, [syncWithBackend]);

  const handleAnalyzeSubmit = async (values) => {
    setAnalyzing(true);
    setAnalysisError('');
    setLastAnalyzedInput({ ...values });

    try {
      const { data, usedMock } = await analyzeEmail(values, { allowMockFallback: true });
      setAnalysisResult(data);
      if (usedMock) {
        setApiStatus('offline');
      } else {
        setApiStatus('online');
        if (data.prediction_source) {
          setActiveSource(data.prediction_source);
        }
      }

      const historyEntry = {
        ...data,
        id: data.id || Date.now(),
        subject: values.subject.trim(),
        sender: values.sender.trim() || null,
        body_preview:
          values.body.trim().length > 220
            ? `${values.body.trim().slice(0, 220)}...`
            : values.body.trim(),
        created_at: data.analyzed_at || new Date().toISOString(),
      };

      setHistory((prev) => [
        historyEntry,
        ...prev.filter((item) => item.id !== historyEntry.id),
      ]);
    } catch (err) {
      setAnalysisError(err.message || 'Unable to analyze this email right now.');
      setAnalysisResult(null);
    } finally {
      setAnalyzing(false);
    }
  };

  const handleResetForm = () => {
    setFormValues(EMPTY_FORM);
    setAnalysisResult(null);
    setAnalysisError('');
    setLastAnalyzedInput(null);
  };

  const handleAuthenticated = (session) => {
    setUser(session);
  };

  const handleContinueGuest = () => {
    setUser(startGuestSession());
  };

  const handleSignOut = () => {
    clearSession();
    setUser(null);
    setMobileOpen(false);
    setSelectedHistoryItem(null);
  };

  if (!user) {
    return (
      <AuthPage
        onAuthenticated={handleAuthenticated}
        onContinueGuest={handleContinueGuest}
      />
    );
  }

  return (
    <div className="flex min-h-screen bg-[#F4F7FB]">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        apiStatus={apiStatus}
        onCheckHealth={syncWithBackend}
        checkingHealth={checkingHealth}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        historyCount={history.length}
        user={user}
        onSignOut={handleSignOut}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          activeTab={activeTab}
          apiStatus={apiStatus}
          activeSource={activeSource}
          onOpenMobile={() => setMobileOpen(true)}
          onRefresh={syncWithBackend}
          refreshing={checkingHealth || loadingHistory}
          onQuickAnalyze={() => setActiveTab('analyze')}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {activeTab === 'overview' && (
            <OverviewSection
              history={history}
              loadingHistory={loadingHistory}
              onSelectItem={setSelectedHistoryItem}
              onNavigateAnalyze={() => setActiveTab('analyze')}
              onNavigateHistory={() => setActiveTab('history')}
            />
          )}

          {activeTab === 'analyze' && (
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
              <div className="xl:col-span-5">
                <EmailAnalyzerForm
                  formValues={formValues}
                  onChange={setFormValues}
                  onSubmit={handleAnalyzeSubmit}
                  onReset={handleResetForm}
                  loading={analyzing}
                />
              </div>
              <div className="xl:col-span-7">
                <ResultPanel
                  result={analysisResult}
                  loading={analyzing}
                  error={analysisError}
                  onRetry={() => lastAnalyzedInput && handleAnalyzeSubmit(lastAnalyzedInput)}
                  analyzedInput={lastAnalyzedInput}
                />
              </div>
            </div>
          )}

          {activeTab === 'history' && (
            <div className="rounded-xl border border-slate-200/80 bg-white shadow-xs animate-fade-in-up">
              <div className="border-b border-slate-100 px-5 py-4">
                <h2 className="text-base font-semibold text-slate-900">All Scanned Emails</h2>
                <p className="text-xs text-slate-500">
                  {apiStatus === 'online'
                    ? 'Synced with the live FastAPI SQLite history endpoint.'
                    : 'Showing local mock/session history until the FastAPI backend is connected.'}
                </p>
              </div>
              <HistoryTable
                items={history}
                loading={loadingHistory}
                onSelect={setSelectedHistoryItem}
                showControls
              />
            </div>
          )}
        </main>
      </div>

      <DetailDrawer
        item={selectedHistoryItem}
        onClose={() => setSelectedHistoryItem(null)}
      />
    </div>
  );
}
