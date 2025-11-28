import React from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Button } from './ui/button';
import { 
  LayoutDashboard, 
  BookOpen, 
  FileText, 
  Users, 
  BarChart3, 
  Shield, 
  LogOut,
  Menu
} from 'lucide-react';
import { Sheet, SheetContent, SheetTrigger } from './ui/sheet';

function Layout({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const user = JSON.parse(localStorage.getItem('user') || '{}');

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    window.location.href = '/login';
  };

  const adminLinks = [
    { to: '/admin', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/admin/question-banks', icon: BookOpen, label: 'Question Banks' },
    { to: '/admin/tests', icon: FileText, label: 'Tests' },
    { to: '/admin/users', icon: Users, label: 'Users' },
    { to: '/admin/analytics', icon: BarChart3, label: 'Analytics' },
    { to: '/admin/audit-logs', icon: Shield, label: 'Audit Logs' },
  ];

  const userLinks = [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  ];

  const links = (user.role === 'admin' || user.role === 'super_admin') ? adminLinks : userLinks;

  const renderNavLinks = () => (
    <nav className="space-y-2">
      {links.map((link) => {
        const Icon = link.icon;
        const isActive = location.pathname === link.to || location.pathname.startsWith(link.to + '/');
        return (
          <Link
            key={link.to}
            to={link.to}
            data-testid={`nav-${link.label.toLowerCase().replace(/\s+/g, '-')}`}
            className={`flex items-center space-x-3 px-4 py-3 rounded-lg transition-all ${
              isActive
                ? 'bg-blue-600 text-white shadow-md'
                : 'text-gray-700 hover:bg-gray-100'
            }`}
          >
            <Icon className="w-5 h-5" />
            <span className="font-medium">{link.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Mobile Header */}
      <div className="lg:hidden fixed top-0 left-0 right-0 h-16 bg-white border-b border-gray-200 px-4 flex items-center justify-between z-50">
        <div className="flex items-center">
          <img src="/himt-logo.png" alt="HIMT Logo" className="h-8 w-auto mr-2" />
          <h1 className="text-lg font-bold text-blue-600">HIMT ExamPoint</h1>
        </div>
        <Sheet>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" data-testid="mobile-menu-button">
              <Menu className="w-6 h-6" />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-64 p-0">
            <div className="p-6">
              <div className="flex items-center mb-6">
                <img src="/himt-logo.png" alt="HIMT Logo" className="h-10 w-auto mr-2" />
                <h2 className="text-xl font-bold text-blue-600">HIMT ExamPoint</h2>
              </div>
              {renderNavLinks()}
              <div className="mt-6 pt-6 border-t border-gray-200">
                <div className="mb-4">
                  <p className="font-medium text-gray-900">{user.name}</p>
                  <p className="text-sm text-gray-500">{user.email}</p>
                  <span className="inline-block mt-2 px-2 py-1 text-xs rounded-full bg-blue-100 text-blue-700">
                    {user.role}
                  </span>
                </div>
                <Button
                  variant="outline"
                  className="w-full"
                  onClick={handleLogout}
                  data-testid="logout-button"
                >
                  <LogOut className="w-4 h-4 mr-2" />
                  Logout
                </Button>
              </div>
            </div>
          </SheetContent>
        </Sheet>
      </div>

      {/* Desktop Sidebar */}
      <aside className="hidden lg:block fixed left-0 top-0 bottom-0 w-64 bg-white border-r border-gray-200">
        <div className="p-6">
          <div className="flex items-center mb-8">
            <img src="/himt-logo.png" alt="HIMT Logo" className="h-12 w-auto mr-2" />
            <h2 className="text-xl font-bold text-blue-600">HIMT ExamPoint</h2>
          </div>
          {renderNavLinks()}
          <div className="mt-8 pt-6 border-t border-gray-200">
            <div className="mb-4">
              <p className="font-medium text-gray-900" data-testid="user-name">{user.name}</p>
              <p className="text-sm text-gray-500" data-testid="user-email">{user.email}</p>
              <span className="inline-block mt-2 px-2 py-1 text-xs rounded-full bg-blue-100 text-blue-700">
                {user.role}
              </span>
            </div>
            <Button
              variant="outline"
              className="w-full"
              onClick={handleLogout}
              data-testid="logout-button-desktop"
            >
              <LogOut className="w-4 h-4 mr-2" />
              Logout
            </Button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="lg:ml-64 pt-16 lg:pt-0">
        <div className="p-6">
          {children}
        </div>
      </main>
    </div>
  );
}

export default Layout;