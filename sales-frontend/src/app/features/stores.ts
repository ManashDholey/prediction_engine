import { Injectable } from '@angular/core';
import { WorkspaceStore } from './workspace.store';
// Every route owns its instance. Keep HTTP lifecycles and session cleanup identical.
@Injectable()
export class DashboardStore extends WorkspaceStore {}
@Injectable()
export class CustomersStore extends WorkspaceStore {}
@Injectable()
export class TerritoriesStore extends WorkspaceStore {}
@Injectable()
export class OpportunitiesStore extends WorkspaceStore {}
@Injectable()
export class ReportsStore extends WorkspaceStore {}
@Injectable()
export class UsersStore extends WorkspaceStore {}
@Injectable()
export class IngestionStore extends WorkspaceStore {}
@Injectable()
export class ModelsStore extends WorkspaceStore {}
@Injectable()
export class DatasetsStore extends WorkspaceStore {}
@Injectable()
export class PriorityStore extends WorkspaceStore {}
@Injectable()
export class AlertsStore extends WorkspaceStore {}
@Injectable()
export class ForecastStore extends WorkspaceStore {}
@Injectable()
export class VisitPlanStore extends WorkspaceStore {}
@Injectable()
export class AssistantStore extends WorkspaceStore {}
@Injectable()
export class QualityStore extends WorkspaceStore {}
export const stores: Record<string, typeof WorkspaceStore> = {
  system: WorkspaceStore,
  dashboard: DashboardStore,
  customers: CustomersStore,
  territories: TerritoriesStore,
  opportunities: OpportunitiesStore,
  reports: ReportsStore,
  'admin/users': UsersStore,
  'admin/ingestion': IngestionStore,
  models: ModelsStore,
  datasets: DatasetsStore,
  priorities: PriorityStore,
  alerts: AlertsStore,
  forecasts: ForecastStore,
  'visit-plans': VisitPlanStore,
  assistant: AssistantStore,
  'data-quality': QualityStore,
};
