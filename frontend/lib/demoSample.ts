/**
 * What the demo pop-up says the sample person has. Kept in step by hand with
 * `backend/app/features/demo/sample.py`, which is what each demo user really gets.
 *
 * Stock and fund values are left out on purpose: they move with live prices, so only their
 * names are listed here.
 */

export const DEMO_PERSON = {
  name: 'Jay',
  born: new Date(1998, 9, 14),
  work: 'salaried',
  city: 'New Delhi',
  retireAt: 60,
};

/** One line in an opened section: a name, and its amount when it has one. */
export interface DemoLine {
  label: string;
  value?: string;
}

export interface DemoGroup {
  heading?: string;
  lines: DemoLine[];
}

export interface DemoSection {
  key: 'cash-flow' | 'loans' | 'investments' | 'assets' | 'cover';
  title: string;
  summary: string;
  groups: DemoGroup[];
}

export const DEMO_SECTIONS: DemoSection[] = [
  {
    key: 'cash-flow',
    title: 'Income and spends',
    summary: 'Salary ₹1,43,113 a month · spends ₹47,000 a month',
    groups: [
      { heading: 'Income', lines: [{ label: 'Salary', value: '₹1,43,113 / month' }] },
      {
        heading: 'Spends',
        lines: [
          { label: 'Groceries & household', value: '₹2,000' },
          { label: 'Transport & commute', value: '₹6,000' },
          { label: 'Utilities', value: '₹3,000' },
          { label: 'Dining & lifestyle', value: '₹5,000' },
          { label: 'Subscriptions', value: '₹1,000' },
          { label: 'Other spends', value: '₹30,000' },
        ],
      },
    ],
  },
  {
    key: 'loans',
    title: 'Loans',
    summary: '4 loans · ₹45.3 lakh left · EMI ₹67,456 a month',
    groups: [
      {
        lines: [
          { label: 'Home loan, SBI', value: '₹19,17,978 left · EMI ₹22,045' },
          { label: 'Home loan, HDFC Bank', value: '₹14,87,783 left · EMI ₹13,946' },
          { label: 'Personal loan, ICICI Bank', value: '₹10,75,625 left · EMI ₹23,940' },
          { label: 'Education loan, Bank of Baroda', value: '₹45,150 left · EMI ₹7,525' },
        ],
      },
    ],
  },
  {
    key: 'investments',
    title: 'Investments',
    summary: '8 stocks · 6 mutual funds · PPF and EPF ₹4.03 lakh',
    groups: [
      {
        heading: 'Stocks',
        lines: [
          { label: 'ITC' },
          { label: 'Tata Motors Passenger Vehicles' },
          { label: 'Infosys' },
          { label: 'Reliance Industries' },
          { label: 'Power Mech Projects' },
          { label: 'HDFC Bank' },
          { label: 'Bharti Airtel' },
          { label: 'Asian Paints' },
        ],
      },
      {
        heading: 'Mutual funds',
        lines: [
          { label: 'Kotak Multi Cap Fund' },
          { label: 'Nippon India Multi Cap Fund' },
          { label: 'Quant ELSS Tax Saver Fund' },
          { label: 'Parag Parikh Flexi Cap Fund' },
          { label: 'HDFC Balanced Advantage Fund' },
          { label: 'UTI Nifty 50 Index Fund' },
        ],
      },
      {
        heading: 'Retirement savings',
        lines: [
          { label: 'PPF, 2 accounts', value: '₹73,562' },
          { label: 'EPF', value: '₹3,29,160 · ₹3,605 / month' },
        ],
      },
    ],
  },
  {
    key: 'assets',
    title: 'Property, gold and cash',
    summary: 'Flat ₹55 lakh · gold ₹2.36 lakh · bank ₹2.58 lakh',
    groups: [
      {
        lines: [
          { label: 'Flat in New Delhi, lives in it', value: '₹55,00,000' },
          { label: 'Physical gold, 18 g', value: '₹2,35,872' },
          { label: 'Axis Bank salary account', value: '₹25,000' },
          { label: 'HDFC Bank savings account', value: '₹2,33,000' },
        ],
      },
    ],
  },
  {
    key: 'cover',
    title: 'Insurance and goals',
    summary: 'Health cover ₹50 lakh · no life cover · 2 goals',
    groups: [
      {
        heading: 'Insurance',
        lines: [
          { label: 'ICICI Lombard Elevate, health', value: '₹50 lakh · ₹16,672 / year' },
          { label: 'Life cover', value: 'None' },
        ],
      },
      {
        heading: "Goals, in today's money",
        lines: [
          { label: 'Retirement by 2058', value: '₹96.6 lakh' },
          { label: 'Lifestyle upgrade by 2030', value: '₹8 lakh' },
        ],
      },
    ],
  },
];

/** Full years between the birth date and today. */
export function ageToday(born: Date, today = new Date()): number {
  const birthdayPassed =
    today.getMonth() > born.getMonth() ||
    (today.getMonth() === born.getMonth() && today.getDate() >= born.getDate());

  return today.getFullYear() - born.getFullYear() - (birthdayPassed ? 0 : 1);
}
