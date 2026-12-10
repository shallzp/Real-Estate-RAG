import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import MainLayout from '../components/layout/MainLayout.jsx';
import AppDataProvider from '../store/AppDataProvider';
import ChatHistoryProvider from '../store/ChatHistoryProvider';
import '../styles.css';

export const metadata: Metadata = {
  title: 'Real Estate Assistant',
  description: 'Property knowledge workspace',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <ChatHistoryProvider>
          <AppDataProvider>
            <MainLayout>{children}</MainLayout>
          </AppDataProvider>
        </ChatHistoryProvider>
      </body>
    </html>
  );
}
