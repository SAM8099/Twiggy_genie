
export const RULES = [
  ["At least 10 characters", (p) => p.length >= 10],
  ["A lowercase letter", (p) => /[a-z]/.test(p)],
  ["An uppercase letter", (p) => /[A-Z]/.test(p)],
  ["A number", (p) => /\d/.test(p)],
  ["A special character", (p) => /[^A-Za-z0-9\s]/.test(p)],
];
export const passwordOk = (p) => RULES.every(([, test]) => test(p));