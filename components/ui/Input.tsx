import React, { useState } from 'react';
import { InfoIcon } from '../icons/InfoIcon';

interface CurrencyInputProps {
  label: string;
  name: string;
  value: number;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  tooltip?: string;
}

export const CurrencyInput: React.FC<CurrencyInputProps> = ({ label, name, value, onChange, tooltip }) => {
  const [isFocused, setIsFocused] = useState(false);

  const format = (num: number): string => {
    return isNaN(num) ? '' : num.toLocaleString('en-US');
  };

  const displayValue = isFocused ? (value === 0 ? '' : value.toString()) : format(value);

  const handleFocus = (e: React.FocusEvent<HTMLInputElement>) => {
    setIsFocused(true);
    // Use timeout to ensure select() fires after the re-render.
    const target = e.target;
    setTimeout(() => {
        target.select();
    }, 0);
  };
  
  const handleBlur = () => {
    setIsFocused(false);
    // If input is empty on blur, reset it to 0
    if (value.toString() === '') {
        onChange({
            target: {
                name,
                value: '0'
            }
        } as React.ChangeEvent<HTMLInputElement>);
    }
  }


  return (
    <div>
      <label className="flex items-center text-lg font-medium text-gray-700">
        {label}
        {tooltip && (
          <span className="ml-2 group relative">
            <InfoIcon />
            <span className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 w-48 p-2 bg-gray-800 text-white text-xs rounded-md opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10">
              {tooltip}
            </span>
          </span>
        )}
      </label>
      <div className="mt-1 relative rounded-md shadow-sm">
        <div className="pointer-events-none absolute inset-y-0 left-0 pl-4 flex items-center">
          <span className="text-gray-500 text-lg">$</span>
        </div>
        <input
          type="text"
          inputMode="numeric"
          pattern="[0-9,]*"
          name={name}
          value={displayValue}
          onChange={onChange}
          onFocus={handleFocus}
          onBlur={handleBlur}
          className="block w-full pl-10 pr-4 py-4 border-gray-300 rounded-md focus:ring-secondary focus:border-secondary text-lg"
        />
      </div>
    </div>
  );
};