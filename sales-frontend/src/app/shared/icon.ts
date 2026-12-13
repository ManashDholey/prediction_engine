import { Component, input } from '@angular/core';
import {
  LayoutDashboard,
  Users,
  Map,
  Target,
  FileText,
  ChartNoAxesCombined,
  Database,
  UserCog,
  CloudUpload,
  ClipboardCheck,
  Bell,
  ShieldCheck,
  CalendarRange,
  Route,
  MessagesSquare,
  Sun,
  Moon,
  LogOut,
  Menu,
  X,
  ArrowRight,
  ArrowLeft,
  ChevronRight,
  Mail,
  LockKeyhole,
  Eye,
  EyeOff,
  Search,
  RefreshCw,
  Plus,
  Download,
  TrendingUp,
  ShoppingBag,
  CircleDollarSign,
  Check,
  ChevronsUpDown,
  ChevronDown,
  Activity,
  Building2,
} from 'lucide';
const icons = {
  LayoutDashboard,
  Users,
  Map,
  Target,
  FileText,
  ChartNoAxesCombined,
  Database,
  UserCog,
  CloudUpload,
  ClipboardCheck,
  Bell,
  ShieldCheck,
  CalendarRange,
  Route,
  MessagesSquare,
  Sun,
  Moon,
  LogOut,
  Menu,
  X,
  ArrowRight,
  ArrowLeft,
  ChevronRight,
  Mail,
  LockKeyhole,
  Eye,
  EyeOff,
  Search,
  RefreshCw,
  Plus,
  Download,
  TrendingUp,
  ShoppingBag,
  CircleDollarSign,
  Check,
  ChevronsUpDown,
  ChevronDown,
  Activity,
  Building2,
};
export type IconName = keyof typeof icons;
@Component({ selector: 'ui-icon', template: '', host: { 'aria-hidden': 'true' } })
export class Icon {
  name = input.required<IconName>();
  private el = inject(ElementRef<HTMLElement>);
  constructor() {
    effect(() => {
      this.el.nativeElement.replaceChildren(
        createElement(icons[this.name()], { width: 19, height: 19, 'stroke-width': 1.8 }),
      );
    });
  }
}
import { inject, ElementRef, effect } from '@angular/core';
import { createElement } from 'lucide';
@Component({
  selector: 'brand-mark',
  template: `<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
      <rect width="34" height="34" rx="10" fill="#087b70" />
      <path d="M6 24L13 10L17 18L21 10L28 24H23L21 19L17 27L13 19L11 24Z" fill="white" />
      <circle cx="17" cy="8" r="2.1" fill="#b5edb2" /></svg
    >Meridian`,
})
export class Brand {}
