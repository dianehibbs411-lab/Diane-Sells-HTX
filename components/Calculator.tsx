import React, { useState, useEffect, useCallback } from 'react';
import type { CalculatorInputs, CalculationResults, AIGenerateContentRequest } from '../types';
import { getFinancialInsights } from '../services/geminiService';
import { Card } from './ui/Card';
import { CurrencyInput } from './ui/Input';

const SELLING_COST_PERCENT = 0.06; // 6% for realtor fees, closing costs, etc.

const Calculator: React.FC = () => {
  const [inputs, setInputs] = useState<CalculatorInputs>({
    currentHomeValue: 500000,
    currentMortgageBalance: 250000,
    currentMortgagePAndI: 1400,
    currentTAndI: 400,
    totalDebt: 30000,
    totalDebtPayment: 700,
    desiredMonthlyPayment: 2000,
    newInterestRate: 7.0,
  });

  const [results, setResults] = useState<CalculationResults | null>(null);
  const [aiInsight, setAiInsight] = useState('');
  const [isLoadingAi, setIsLoadingAi] = useState(false);

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    const isFloat = ['newInterestRate'].includes(name);
    // Allow empty value for float fields
    const numericValue = isFloat ? parseFloat(value) : parseInt(value.replace(/,/g, ''), 10) || 0;
    
    if (isFloat && value === '') {
        setInputs(prev => ({ ...prev, [name]: '' }));
    } else {
        setInputs(prev => ({ ...prev, [name]: numericValue }));
    }
  };
  
  const handleFloatBlur = (e: React.FocusEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    if (value === '') {
        setInputs(prev => ({ ...prev, [name]: 0 }));
    }
  };

  const calculateAffordability = useCallback(() => {
    const {
      currentHomeValue,
      currentMortgageBalance,
      currentMortgagePAndI,
      currentTAndI,
      totalDebt,
      desiredMonthlyPayment,
      newInterestRate,
    } = inputs;

    // All available cash from equity after sale costs and debt payoff becomes the down payment
    const netEquity = (currentHomeValue * (1 - SELLING_COST_PERCENT)) - currentMortgageBalance;
    const downPayment = netEquity - totalDebt;
    
    if (downPayment <= 0 || !newInterestRate || newInterestRate <= 0) {
      setResults({
        netEquity,
        downPayment: downPayment > 0 ? downPayment : 0,
        affordableHomePrice: 0,
        newLoanAmount: 0,
        newPAndI: 0,
        newTAndI: 0,
        newTotalPayment: 0,
        isFeasible: false,
      });
      return;
    }
    
    const currentTotalMortgagePayment = currentMortgagePAndI + currentTAndI;
    // Default to 25% if current payment is zero to avoid division by zero
    const taxInsurancePercentage = currentTotalMortgagePayment > 0 ? currentTAndI / currentTotalMortgagePayment : 0.25;

    const newTAndI = desiredMonthlyPayment * taxInsurancePercentage;
    const newPAndI = desiredMonthlyPayment - newTAndI;

    if (newPAndI <= 0) {
        setResults({ netEquity, downPayment, isFeasible: false, affordableHomePrice: 0, newLoanAmount: 0, newPAndI: 0, newTAndI: 0, newTotalPayment: 0 });
        return;
    }

    const monthlyInterestRate = (newInterestRate / 100) / 12;
    const termInMonths = 360; // 30 years

    const loanConstant = (monthlyInterestRate * Math.pow(1 + monthlyInterestRate, termInMonths)) / (Math.pow(1 + monthlyInterestRate, termInMonths) - 1);
    
    const newLoanAmount = loanConstant > 0 ? newPAndI / loanConstant : 0;
    const affordableHomePrice = newLoanAmount + downPayment;

    const isFeasible = affordableHomePrice > 0 && newLoanAmount > 0;

    if (!isFeasible) {
        setResults({ netEquity, downPayment, isFeasible: false, affordableHomePrice: 0, newLoanAmount: 0, newPAndI: 0, newTAndI: 0, newTotalPayment: 0 });
        return;
    }
    
    const newTotalPayment = newPAndI + newTAndI;

    setResults({
      netEquity,
      downPayment,
      affordableHomePrice,
      newLoanAmount,
      newPAndI,
      newTAndI,
      newTotalPayment,
      isFeasible: true,
    });
  }, [inputs]);

  useEffect(() => {
    calculateAffordability();
    setAiInsight(''); // Reset AI insight when inputs change
  }, [calculateAffordability]);
  
  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(value);
  };

  const handleGetInsights = async () => {
    if (!results || !results.isFeasible) return;
    setIsLoadingAi(true);
    setAiInsight('');
    const scenario: AIGenerateContentRequest = {
        currentMortgagePayment: inputs.currentMortgagePAndI + inputs.currentTAndI,
        totalDebtPayment: inputs.totalDebtPayment,
        totalDebt: inputs.totalDebt,
        downPayment: results.downPayment,
        newInterestRate: inputs.newInterestRate as number,
        affordableHomePrice: results.affordableHomePrice,
        newTotalPayment: inputs.desiredMonthlyPayment,
    };
    const insight = await getFinancialInsights(scenario);
    setAiInsight(insight);
    setIsLoadingAi(false);
  }

  const handleFocus = (e: React.FocusEvent<HTMLInputElement>) => {
    // Use a timeout to ensure the select() runs after any state-driven re-renders.
    const target = e.target;
    setTimeout(() => {
      target.select();
    }, 0);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-start">
      {/* Input Column */}
      <div className="flex flex-col gap-6">
        <Card title="Your Current Situation">
          <CurrencyInput label="Current Home Value" name="currentHomeValue" value={inputs.currentHomeValue} onChange={handleInputChange} />
          <CurrencyInput label="Current Mortgage Balance" name="currentMortgageBalance" value={inputs.currentMortgageBalance} onChange={handleInputChange} />
          <CurrencyInput label="Current Mortgage P&I" name="currentMortgagePAndI" value={inputs.currentMortgagePAndI} onChange={handleInputChange} tooltip="Principal and Interest portion of your mortgage payment." />
          <CurrencyInput label="Current Monthly Taxes & Insurance" name="currentTAndI" value={inputs.currentTAndI} onChange={handleInputChange} tooltip="Property taxes and homeowner's insurance portion." />
          <CurrencyInput label="Total Other Debt Balance" name="totalDebt" value={inputs.totalDebt} onChange={handleInputChange} tooltip="Sum of credit cards, car loans, etc." />
          <CurrencyInput label="Total Monthly Debt Payments" name="totalDebtPayment" value={inputs.totalDebtPayment} onChange={handleInputChange} tooltip="Sum of minimum payments for the debts above."/>
        </Card>
        <Card title="New Home Assumptions">
           <CurrencyInput label="Desired New Monthly Payment" name="desiredMonthlyPayment" value={inputs.desiredMonthlyPayment} onChange={handleInputChange} tooltip="Your target total monthly payment (PITI) for the new home." />
          <div>
            <label className="block text-lg font-medium text-gray-700">New Mortgage Interest Rate (%)</label>
            <input type="number" name="newInterestRate" value={inputs.newInterestRate} onChange={handleInputChange} onFocus={handleFocus} onBlur={handleFloatBlur} step="0.125" className="mt-1 block w-full px-4 py-4 bg-white border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-secondary focus:border-secondary text-lg" />
          </div>
        </Card>
      </div>

      {/* Results Column */}
      <div className="sticky top-8 flex flex-col gap-6">
        <Card title="Your Potential Future" titleClassName="text-white" headerClassName="bg-secondary">
          {results && results.isFeasible ? (
            <div className="text-center">
              <p className="text-2xl text-gray-600">For your target payment, you could afford a new home worth</p>
              <p className="text-6xl font-bold text-primary my-2">{formatCurrency(results.affordableHomePrice)}</p>
              <p className="text-xl text-gray-600">by using your full available equity of <span className="font-semibold">{formatCurrency(results.downPayment)}</span> as a down payment.</p>
            </div>
          ) : (
            <div className="text-center p-4 bg-yellow-100 border-l-4 border-yellow-500 text-yellow-700">
                <p className="font-bold">Not Feasible</p>
                <p>Based on the numbers provided, there isn't enough equity to pay off debts and afford a home with that monthly payment. Try adjusting the values.</p>
            </div>
          )}
        </Card>
        
        {results && results.isFeasible && (
            <Card title="How Your Equity is Used">
                 <div className="space-y-2 text-lg">
                    <div className="flex justify-between items-center">
                        <span>Net Equity from Sale</span>
                        <span className="font-semibold text-green-600">+ {formatCurrency(results.netEquity)}</span>
                    </div>
                     <div className="flex justify-between items-center">
                        <span>Debt Payoff</span>
                        <span className="font-semibold text-red-600">- {formatCurrency(inputs.totalDebt)}</span>
                    </div>
                    <div className="flex justify-between items-center pt-2 mt-2 border-t font-bold text-xl">
                        <span>Available for Down Payment</span>
                        <span className="text-primary">{formatCurrency(results.downPayment)}</span>
                    </div>
                </div>
                <p className="text-base text-center text-gray-500 mt-4">This entire amount is applied as your down payment on the new home.</p>
            </Card>
        )}

        {results && results.isFeasible && (
            <Card title="Monthly Payment Comparison">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-center">
                    <div className="bg-red-50 p-4 rounded-lg">
                        <h4 className="font-bold text-2xl text-red-800">Current Situation</h4>
                        <div className="divide-y divide-red-200 mt-2 text-lg">
                            <div className="flex justify-between py-1"><span>Mortgage (PITI)</span><strong>{formatCurrency(inputs.currentMortgagePAndI + inputs.currentTAndI)}</strong></div>
                            <div className="flex justify-between py-1"><span>Other Debts</span><strong>{formatCurrency(inputs.totalDebtPayment)}</strong></div>
                        </div>
                        <div className="flex justify-between pt-2 mt-2 border-t-2 border-red-800 font-bold text-xl"><span>Total Outlay</span><span>{formatCurrency(inputs.currentMortgagePAndI + inputs.currentTAndI + inputs.totalDebtPayment)}</span></div>
                    </div>
                    <div className="bg-green-50 p-4 rounded-lg">
                        <h4 className="font-bold text-2xl text-green-800">New Situation</h4>
                        <div className="divide-y divide-green-200 mt-2 text-lg">
                             <div className="flex justify-between py-1"><span>New Mortgage (PITI)</span><strong>{formatCurrency(results.newTotalPayment)}</strong></div>
                             <div className="flex justify-between py-1"><span>Other Debts</span><strong>{formatCurrency(0)}</strong></div>
                        </div>
                        <div className="flex justify-between pt-2 mt-2 border-t-2 border-green-800 font-bold text-xl"><span>Total Outlay</span><span>{formatCurrency(results.newTotalPayment)}</span></div>
                    </div>
                </div>
                 <p className="text-base text-center text-gray-500 mt-4">By hitting your target monthly payment, you could eliminate your other debts and upgrade your home!</p>
            </Card>
        )}

        {results && results.isFeasible && (
            <Card>
                <div className="flex flex-col items-center">
                    <button onClick={handleGetInsights} disabled={isLoadingAi} className="bg-accent hover:bg-green-600 text-white font-bold py-4 px-8 rounded-lg transition duration-300 disabled:bg-gray-400 disabled:cursor-not-allowed text-lg">
                        {isLoadingAi ? 'Generating...' : 'Get AI-Powered Insights'}
                    </button>
                    {isLoadingAi && <div className="mt-4 text-gray-500">Thinking...</div>}
                    {aiInsight && (
                        <div className="mt-4 p-4 bg-blue-50 border border-blue-200 rounded-lg w-full prose prose-lg max-w-none">
                            <div dangerouslySetInnerHTML={{ __html: aiInsight.replace(/\n/g, '<br />') }} />
                        </div>
                    )}
                </div>
            </Card>
        )}
      </div>
    </div>
  );
};

export default Calculator;
