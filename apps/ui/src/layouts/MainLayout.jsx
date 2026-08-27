import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import Button from '../components/common/Button';

function MainLayout() {
  const { role, logout } = useAuth();

  return (
    <div className="layout layout--main">
      <header className="layout__header">
        <div className="layout__brand">LLM Gateway Console</div>
        <nav>
          <NavLink to="/dashboard" className={({ isActive }) => (isActive ? 'active' : '')}>Dashboard</NavLink>
          <NavLink to="/models" className={({ isActive }) => (isActive ? 'active' : '')}>Models</NavLink>
          <NavLink to="/users" className={({ isActive }) => (isActive ? 'active' : '')}>Users &amp; Keys</NavLink>
          <NavLink to="/playground" className={({ isActive }) => (isActive ? 'active' : '')}>Playground</NavLink>
        </nav>
        <div className="layout__user">
          <span className="badge">{role}</span>
          <Button label="Log out" variant="secondary" onClick={logout} />
        </div>
      </header>
      <main className="layout__content">
        <Outlet />
      </main>
      <footer className="layout__footer">
        <p>Intelligent LLM Gateway &mdash; POC console</p>
      </footer>
    </div>
  );
}

export default MainLayout;
