import { useCallback, useEffect, useState } from 'react';
import { Building2, ShieldCheck, Truck, UserCheck, Users } from 'lucide-react';
import { accessApi } from '../api/accessApi';
import { useAuth } from '../hooks/useAuth';
import { getRoleLabel } from '../utils/identity';
import '../styles/access-management.css';

const manageableRoles = {
  super_admin: ['admin', 'sub_admin', 'operator', 'viewer', 'truck'],
  admin: ['sub_admin', 'operator', 'viewer', 'truck'],
  sub_admin: ['operator', 'viewer', 'truck'],
};

const errors = {
  EMAIL_EXISTS: 'That email address already has an account.',
  VEHICLE_ALREADY_REGISTERED: 'That registration or VIN is already in use.',
  VEHICLE_NOT_FOUND: 'The assigned vehicle is no longer available.',
  INSUFFICIENT_PERMISSIONS: 'Your role cannot perform this action.',
};

function errorMessage(error) {
  return errors[error?.detail] ?? 'The request could not be completed. Check your entries and try again.';
}

function CredentialsFields() {
  return (
    <>
      <label>Full name<input name="full_name" required maxLength={120} autoComplete="off" /></label>
      <label>Email<input name="email" type="email" required maxLength={255} autoComplete="off" /></label>
      <label>Initial password<input name="password" type="password" required minLength={8} maxLength={256} autoComplete="new-password" /></label>
    </>
  );
}

function FormPanel({ title, action, onSave, children }) {
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState(null);

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setFeedback(null);
    try {
      await onSave(Object.fromEntries(new FormData(form)));
      form.reset();
      setFeedback({ message: `${title} completed.` });
    } catch (error) {
      setFeedback({ message: errorMessage(error), error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="access-panel access-form" onSubmit={submit}>
      <h2>{title}</h2>
      <fieldset disabled={busy}>{children}</fieldset>
      <button className="access-primary" disabled={busy} type="submit">{busy ? 'Saving…' : action}</button>
      {feedback && <p role={feedback.error ? 'alert' : 'status'}>{feedback.message}</p>}
    </form>
  );
}

function VehicleSelect({ companyId, revision }) {
  const [offset, setOffset] = useState(0);
  const [vehicles, setVehicles] = useState([]);
  const [count, setCount] = useState(0);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let current = true;
    accessApi.vehicles(companyId, offset).then(({ data, count }) => {
      if (!current) return;
      setVehicles(data);
      setCount(count);
      setReady(true);
      setError('');
    }).catch((failure) => {
      if (current) setError(errorMessage(failure));
    });
    return () => { current = false; };
  }, [companyId, offset, revision]);

  function changePage(next) {
    setReady(false);
    setOffset(next);
  }

  return (
    <>
      <label>Assigned vehicle
        <select name="vehicle_id" key={offset} defaultValue="" required aria-busy={!ready}>
          <option value="">{ready ? 'Select a vehicle' : 'Loading vehicles…'}</option>
          {ready && vehicles.map((vehicle) => (
            <option key={vehicle.vehicle_id} value={vehicle.vehicle_id}>
              {vehicle.registration_number} · {vehicle.manufacturer} {vehicle.model}
            </option>
          ))}
        </select>
      </label>
      {ready && count === 0 && <p>Register a vehicle before creating a truck account.</p>}
      {error && <p role="alert">{error}</p>}
      {count > 100 && (
        <div className="access-actions">
          <button type="button" disabled={!ready || offset === 0} onClick={() => changePage(offset - 100)}>Previous vehicles</button>
          <button type="button" disabled={!ready || offset + 100 >= count} onClick={() => changePage(offset + 100)}>Next vehicles</button>
        </div>
      )}
    </>
  );
}

function AccountForm({ companyId, permittedRoles, onChanged, vehicleRevision }) {
  const [role, setRole] = useState(permittedRoles[0]);

  return (
    <FormPanel title="Create account" action="Create account" onSave={async (values) => {
      await accessApi.createAccount(companyId, values);
      setRole(permittedRoles[0]);
      onChanged();
    }}>
      <CredentialsFields />
      <label>Role
        <select name="role" value={role} onChange={(event) => setRole(event.target.value)}>
          {permittedRoles.map((option) => <option key={option} value={option}>{getRoleLabel(option)}</option>)}
        </select>
      </label>
      {role === 'truck' && <VehicleSelect companyId={companyId} revision={vehicleRevision} />}
    </FormPanel>
  );
}

function Accounts({ companyId, managerRole, onChanged }) {
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [vehicleRevision, setVehicleRevision] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [pendingId, setPendingId] = useState(null);
  const permittedRoles = manageableRoles[managerRole];

  useEffect(() => {
    let current = true;
    accessApi.accounts(companyId, offset).then((response) => {
      if (!current) return;
      setResult(response);
      setError('');
    }).catch((failure) => {
      if (current) setError(errorMessage(failure));
    });
    return () => { current = false; };
  }, [companyId, offset, revision]);

  function refreshAccounts() {
    setRevision((value) => value + 1);
    onChanged?.();
  }

  async function toggle(account) {
    setPendingId(account.user_id);
    setError('');
    try {
      await accessApi.setAccountStatus(companyId, account.user_id, !account.is_active);
      refreshAccounts();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPendingId(null);
    }
  }

  return (
    <>
      <section className="access-panel">
        <h2>Company accounts</h2>
        {error && <p role="alert">{error}</p>}
        {!result && !error && <p role="status">Loading accounts…</p>}
        {result?.count === 0 && <p>No accounts yet.</p>}
        {result?.data.length > 0 && (
          <div className="access-table">
            <table>
              <thead><tr><th>Account</th><th>Role</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>{result.data.map((account) => (
                <tr key={account.user_id}>
                  <td><strong>{account.full_name}</strong><small>{account.email}</small></td>
                  <td>{getRoleLabel(account.role)}</td>
                  <td>{account.is_active ? 'Active' : 'Disabled'}</td>
                  <td>{permittedRoles.includes(account.role) && (
                    <button type="button" disabled={pendingId !== null} aria-label={`${account.is_active ? 'Disable' : 'Enable'} ${account.full_name}`} onClick={() => toggle(account)}>
                      {account.is_active ? 'Disable' : 'Enable'}
                    </button>
                  )}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
        {result?.count > 50 && <div className="access-actions">
          <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - 50)}>Previous accounts</button>
          <span>{offset + 1}–{Math.min(offset + 50, result.count)} of {result.count}</span>
          <button type="button" disabled={offset + 50 >= result.count} onClick={() => setOffset(offset + 50)}>Next accounts</button>
        </div>}
      </section>
      <div className="access-columns">
        <AccountForm companyId={companyId} permittedRoles={permittedRoles} onChanged={() => {
          setOffset(0);
          refreshAccounts();
        }} vehicleRevision={vehicleRevision} />
        {managerRole !== 'super_admin' && (
          <FormPanel title="Register vehicle" action="Register vehicle" onSave={async ({ year, ...values }) => {
            await accessApi.registerVehicle({ ...values, year: Number(year) });
            setVehicleRevision((value) => value + 1);
          }}>
            <label>Registration<input name="registration_number" required maxLength={50} /></label>
            <label>VIN<input name="vin" required maxLength={17} /></label>
            <label>Manufacturer<input name="manufacturer" required maxLength={50} /></label>
            <label>Model<input name="model" required maxLength={50} /></label>
            <label>Year<input name="year" type="number" required min={1980} max={2100} /></label>
            <label>Fuel type<input name="fuel_type" defaultValue="diesel" required maxLength={20} /></label>
          </FormPanel>
        )}
      </div>
    </>
  );
}

function AccountShell({ children }) {
  const { user, logout } = useAuth();
  return (
    <div className="access-shell">
      <header className="access-header">
        <strong>DriveVitals</strong>
        <div><span>{user.full_name}</span><button type="button" onClick={logout}>Sign out</button></div>
      </header>
      <main className="access-content">{children}</main>
    </div>
  );
}

const activityLabels = {
  account_created: 'created',
  account_disabled: 'disabled',
  account_enabled: 'enabled',
};

export function PlatformDashboard() {
  const [overview, setOverview] = useState(null);
  const [companyId, setCompanyId] = useState('');
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    let current = true;
    accessApi.overview().then(({ data }) => {
      if (!current) return;
      setOverview(data);
      setCompanyId((selected) => selected || data.companies[0]?.company_id || '');
      setError('');
    }).catch((failure) => {
      if (current) setError(errorMessage(failure));
    });
    return () => { current = false; };
  }, [revision]);

  const metrics = overview && [
    [Building2, 'Companies', overview.company_count],
    [Users, 'Company accounts', overview.account_count],
    [UserCheck, 'Active company accounts', overview.active_count],
    [ShieldCheck, 'Active super admins', overview.platform_admin_count],
  ];

  return (
    <AccountShell>
      <h1>Platform administration</h1>
      {error && <p role="alert">{error} <button type="button" onClick={refresh}>Retry</button></p>}
      {!overview && !error && <p role="status">Loading platform overview…</p>}
      {overview && (
        <>
          <div className="access-metrics">
            {metrics.map(([Icon, label, value]) => (
              <div className="access-panel access-metric" key={label}>
                <Icon aria-hidden="true" size={19} /><span>{label}</span><strong>{value}</strong>
              </div>
            ))}
          </div>
          <div className="access-columns">
            <section className="access-panel">
              <h2>Active accounts by role</h2>
              {Object.keys(overview.roles).length === 0 && <p>No active company accounts yet.</p>}
              {Object.entries(overview.roles).map(([role, count]) => (
                <div className="access-role-bar" key={role}>
                  <span>{getRoleLabel(role)}</span>
                  <progress aria-label={getRoleLabel(role)} max={overview.active_count} value={count} />
                  <strong>{count}</strong>
                </div>
              ))}
            </section>
            <FormPanel title="Create company" action="Create company and admin" onSave={async ({ company_name, ...admin }) => {
              const { data } = await accessApi.createCompany({ name: company_name, admin });
              setCompanyId(data.company_id);
              refresh();
            }}>
              <label>Company name<input name="company_name" required maxLength={120} /></label>
              <CredentialsFields />
            </FormPanel>
          </div>
          <section className="access-panel">
            <h2>Companies</h2>
            <label>Manage company
              <select value={companyId} onChange={(event) => setCompanyId(event.target.value)}>
                {overview.companies.map((company) => (
                  <option value={company.company_id} key={company.company_id}>
                    {company.name} · {company.active_count} active / {company.account_count} total
                  </option>
                ))}
              </select>
            </label>
          </section>
          {companyId && <Accounts key={companyId} companyId={companyId} managerRole="super_admin" onChanged={refresh} />}
          <section className="access-panel">
            <h2>Recent access activity</h2>
            {!overview.activity.length && <p>No access changes recorded yet.</p>}
            <ul className="access-activity">
              {overview.activity.map((event) => (
                <li key={event.event_id}>
                  <span>{event.actor_name} {activityLabels[event.action]} {event.account_name} · {event.company_name}</span>
                  <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </AccountShell>
  );
}

export function CompanyAccess() {
  const { user } = useAuth();
  const [name, setName] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    accessApi.company(user.company_id).then(({ data }) => {
      if (current) setName(data.name);
    }).catch((failure) => {
      if (current) setError(errorMessage(failure));
    });
    return () => { current = false; };
  }, [user.company_id]);

  return (
    <div className="access-content">
      <h1>Team access</h1>
      {name && <p>{name}</p>}
      {error && <p role="alert">{error}</p>}
      <Accounts key={user.company_id} companyId={user.company_id} managerRole={user.role} />
    </div>
  );
}

export function AssignedVehicle() {
  const [vehicle, setVehicle] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    accessApi.assignedVehicle().then(({ data }) => {
      if (current) setVehicle(data);
    }).catch((failure) => {
      if (current) setError(errorMessage(failure));
    });
    return () => { current = false; };
  }, []);

  return (
    <AccountShell>
      <h1>Assigned vehicle</h1>
      {error && <p role="alert">{error}</p>}
      {!vehicle && !error && <p role="status">Loading assigned vehicle…</p>}
      {vehicle && <section className="access-panel">
        <Truck aria-hidden="true" />
        <h2>{vehicle.manufacturer} {vehicle.model}</h2>
        <dl className="access-vehicle">
          <div><dt>Registration</dt><dd>{vehicle.registration_number}</dd></div>
          <div><dt>VIN</dt><dd>{vehicle.vin}</dd></div>
          <div><dt>Year</dt><dd>{vehicle.year}</dd></div>
          <div><dt>Fuel type</dt><dd>{vehicle.fuel_type}</dd></div>
          <div><dt>Status</dt><dd>{vehicle.status}</dd></div>
        </dl>
      </section>}
    </AccountShell>
  );
}
