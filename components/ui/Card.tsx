import React from 'react';

interface CardProps {
  title?: string;
  children: React.ReactNode;
  headerClassName?: string;
  titleClassName?: string;
}

export const Card: React.FC<CardProps> = ({ title, children, headerClassName = 'bg-gray-100', titleClassName = 'text-gray-800' }) => {
  return (
    <div className="bg-white rounded-lg shadow-md overflow-hidden">
      {title && (
        <div className={`px-8 py-5 border-b border-gray-200 ${headerClassName}`}>
          <h3 className={`text-2xl font-semibold ${titleClassName}`}>{title}</h3>
        </div>
      )}
      <div className="p-8">
        <div className="flex flex-col gap-6">
          {children}
        </div>
      </div>
    </div>
  );
};