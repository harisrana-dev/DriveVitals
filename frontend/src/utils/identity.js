const LEGACY_COMPANY_ID = '00000000-0000-0000-0000-000000000001';

const roleLabels = {
  super_admin: 'Super Admin',
  sub_admin: 'Sub-admin',
  truck: 'Truck Account',
  admin: 'Fleet Admin',
  operator: 'Fleet Operator',
  viewer: 'Viewer',
};

function getInitials(fullName) {
  if (!fullName) return 'DV';
  const parts = fullName.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'DV';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function getRoleLabel(role) {
  return roleLabels[role] || 'Team Member';
}

function hasRole(user, role) {
  return Boolean(user) && user.role === role;
}

function hasAnyRole(user, roles) {
  return Boolean(user) && Array.isArray(roles) && roles.includes(user.role);
}

function isAdmin(user) {
  return hasRole(user, 'admin');
}

function isOperator(user) {
  return hasRole(user, 'operator');
}

function isViewer(user) {
  return hasRole(user, 'viewer');
}

function hasLegacyLiveAccess(user) {
  return user?.company_id === LEGACY_COMPANY_ID;
}

// Mirrors the backend's require_operator_or_admin: who may change fleet data.
function canOperate(user) {
  return hasAnyRole(user, ['admin', 'sub_admin', 'operator']);
}

function canAccessSettings(user) {
  return isAdmin(user) && hasLegacyLiveAccess(user);
}

export {
  canAccessSettings,
  canOperate,
  getInitials,
  getRoleLabel,
  hasAnyRole,
  hasLegacyLiveAccess,
  hasRole,
  isAdmin,
  isOperator,
  isViewer,
  roleLabels,
};