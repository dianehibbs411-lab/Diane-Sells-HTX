export interface CalculatorInputs {
  currentHomeValue: number;
  currentMortgageBalance: number;
  currentMortgagePAndI: number;
  currentTAndI: number;
  totalDebt: number;
  totalDebtPayment: number;
  desiredMonthlyPayment: number;
  newInterestRate: number | '';
}

export interface CalculationResults {
  netEquity: number;
  downPayment: number;
  affordableHomePrice: number;
  newLoanAmount: number;
  newPAndI: number;
  newTAndI: number;
  newTotalPayment: number;
  isFeasible: boolean;
}

export interface AIGenerateContentRequest {
  currentMortgagePayment: number;
  totalDebtPayment: number;
  totalDebt: number;
  downPayment: number;
  newInterestRate: number;
  affordableHomePrice: number;
  newTotalPayment: number;
}
