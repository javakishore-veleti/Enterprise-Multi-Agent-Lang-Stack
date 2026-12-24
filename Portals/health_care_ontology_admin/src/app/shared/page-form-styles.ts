/**
 * Component styles shared by the Multi-Million Patients pages: native
 * <details> accordions, text inputs and small page helpers. Passed to a
 * component's `styles` array next to its own rules.
 */
export const PAGE_FORM_STYLES = `
  code { background: #ccfbf1; color: #134e4a; padding: 1px 6px; border-radius: 6px; font-size: 0.88em; word-break: break-all; }

  .location { color: #3730a3; font-size: 0.93rem; margin: 0 0 16px; }

  .accordion {
    background: #fff; border: 2px solid #6366f1; border-radius: 12px; margin-bottom: 18px;
    box-shadow: 0 6px 18px rgba(30, 27, 75, 0.12);
    &[open] > .accordion__summary { border-bottom: 1px solid #c7d2fe; }
  }
  .accordion__summary {
    display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 18px;
    cursor: pointer; list-style: none; color: #1e1b4b; font-weight: 700; font-size: 1.02rem;
    &::-webkit-details-marker { display: none; }
    &::after {
      content: ''; width: 8px; height: 8px; flex: none; border-right: 2px solid #3730a3; border-bottom: 2px solid #3730a3;
      transform: rotate(45deg); transition: transform 0.15s ease;
    }
    &:focus-visible { outline: 3px solid #14b8a6; outline-offset: 2px; border-radius: 10px; }
  }
  .accordion[open] > .accordion__summary::after { transform: rotate(-135deg); }
  .accordion__body { padding: 16px 18px 18px; display: grid; gap: 14px; }

  .field { display: grid; gap: 6px; }
  .field-label { font-weight: 700; color: #1e1b4b; font-size: 0.9rem; }
  .hint { color: #3730a3; font-size: 0.85rem; line-height: 1.5; }
  .text-input {
    font: inherit; padding: 10px 12px; border-radius: 10px; border: 2px solid #5eead4; outline: none;
    color: #1e1b4b; background: #fff; width: 100%;
    &:focus { border-color: #0f766e; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
    &:disabled { opacity: 0.6; }
  }
  .field-error { color: #78350f; font-size: 0.88rem; font-weight: 600; }
  .btn--small { padding: 6px 12px; font-size: 0.85rem; }
  .selected-count { font-weight: 700; color: #312e81; background: #e0e7ff; padding: 4px 12px; border-radius: 999px; font-size: 0.85rem; }
  .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
  .job-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  .facts { display: grid; gap: 8px; margin: 0; }
  .facts div { display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; }
  .facts dt { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.08em; color: #0f766e; font-weight: 700; min-width: 150px; }
  .facts dd { margin: 0; color: #1e1b4b; }
`;
