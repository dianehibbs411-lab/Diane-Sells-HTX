import React from 'react';
import Calculator from './components/Calculator';

const App: React.FC = () => {
  return (
    <div className="min-h-screen bg-gray-50 font-sans text-gray-800">
      <header className="bg-primary shadow-md">
        <div className="container mx-auto px-4 py-8">
          <h1 className="text-4xl font-bold text-white tracking-tight">Home Equity & Debt Freedom Calculator</h1>
          <p className="text-blue-200 mt-2 text-lg">Unlock your home's potential to upgrade your life and clear your debts.</p>
        </div>
      </header>
      <main className="container mx-auto p-4 md:py-12 md:px-8">
        <Calculator />
      </main>
      <footer className="text-center py-6 text-gray-500 text-sm">
        <p>&copy; 2024 Your Financial Future. All Rights Reserved.</p>
        <p className="mt-1">This calculator is for informational purposes only. Consult with a financial professional.</p>
      </footer>
    </div>
  );
};

export default App;