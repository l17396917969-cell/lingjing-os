import { Routes, Route, useLocation } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { AppProvider } from '@/context/AppContext';
import { RoleProvider } from '@/context/RoleContext';
import AppShell from '@/components/layout/AppShell';
import DesktopPage from '@/pages/DesktopPage';
import EventLoopPage from '@/pages/EventLoopPage';
import EventLibraryPage from '@/pages/EventLibraryPage';
import EventDefinitionPage from '@/pages/EventDefinitionPage';
import AiDiscoveryLogPage from '@/pages/AiDiscoveryLogPage';
// import AgentQueryPage from '@/pages/AgentQueryPage'; // 隐藏：AI Native 取舍，AI 主动出现在决策卡/意图区，不做独立查询入口
import MessageCenterPage from '@/pages/MessageCenterPage';
import SystemSettingsPage from '@/pages/SystemSettingsPage';
import HRDashboardPage from '@/pages/HRDashboardPage';
import DigitalTwinPage from '@/pages/DigitalTwinPage';
import AppCenterPage from '@/pages/AppCenterPage';
import MaterialShortageWorkbenchPage from '@/pages/MaterialShortageWorkbenchPage';
import SubstitutionReviewPage from '@/pages/SubstitutionReviewPage';
import FacilityAccessWorkbenchPage from '@/pages/FacilityAccessWorkbenchPage';
import IntentGraphExplorePage from '@/pages/IntentGraphExplorePage';
import IntentImpactPredictPage from '@/pages/IntentImpactPredictPage';
import IntentHistoryAttributionPage from '@/pages/IntentHistoryAttributionPage';
import IntentShortageSnapshotPage from '@/pages/IntentShortageSnapshotPage';
import IntentAnswerPage from '@/pages/IntentAnswerPage';
import CosmosPage from '@/pages/CosmosPage';
import AdminRulesPage from '@/pages/AdminRulesPage';
import AuditLogPage from '@/pages/AuditLogPage';
import FlowDemoPage from '@/pages/FlowDemoPage';
import FlowEditorPage from '@/pages/FlowEditorPage';
import FlowListPage from '@/pages/FlowListPage';

export default function App() {
  const location = useLocation();

  return (
    <RoleProvider>
      <AppProvider>
        <AppShell>
          <AnimatePresence mode="wait">
            <Routes key={location.pathname}>
              <Route path="/" element={<DesktopPage />} />
              <Route path="/workbench/material-shortage" element={<MaterialShortageWorkbenchPage />} />
              <Route path="/workbench/substitution-review" element={<SubstitutionReviewPage />} />
              <Route path="/workbench/facility-access" element={<FacilityAccessWorkbenchPage />} />
              <Route path="/intent/graph" element={<IntentGraphExplorePage />} />
              <Route path="/intent/impact" element={<IntentImpactPredictPage />} />
              <Route path="/intent/history" element={<IntentHistoryAttributionPage />} />
              <Route path="/intent/shortage-snapshot" element={<IntentShortageSnapshotPage />} />
              <Route path="/intent/answer" element={<IntentAnswerPage />} />
              <Route path="/app/:appId" element={<EventLoopPage />} />
              <Route path="/library" element={<EventLibraryPage />} />
              <Route path="/apps" element={<AppCenterPage />} />
              {/* <Route path="/agent" element={<AgentQueryPage />} /> 隐藏：AI Native 取舍 */}
              <Route path="/graph" element={<DigitalTwinPage />} />
              <Route path="/cosmos" element={<CosmosPage />} />
              <Route path="/define" element={<EventDefinitionPage />} />
              <Route path="/define/discoveries" element={<AiDiscoveryLogPage />} />
              <Route path="/messages" element={<MessageCenterPage />} />
              <Route path="/hr" element={<HRDashboardPage />} />
              <Route path="/settings" element={<SystemSettingsPage />} />
              <Route path="/admin/rules" element={<AdminRulesPage />} />
              <Route path="/admin/audit-log" element={<AuditLogPage />} />
              <Route path="/admin/flow-demo" element={<FlowDemoPage />} />
              <Route path="/admin/flow-list" element={<FlowListPage />} />
              <Route path="/admin/flow-editor" element={<FlowEditorPage />} />
              <Route path="/admin/flow-editor/:workflowId" element={<FlowEditorPage />} />
            </Routes>
          </AnimatePresence>
        </AppShell>
      </AppProvider>
    </RoleProvider>
  );
}
