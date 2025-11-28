module.exports = {
  extends: ['react-app', 'react-app/jest'],
  rules: {
    'react-hooks/exhaustive-deps': 'warn',
    'react-hooks/set-state-in-effect': 'off',
    'react/no-unescaped-entities': 'off',
  },
};
