import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';

interface ScannerOverlayProps {
  isActive: boolean;
}

export const ScannerOverlay: React.FC<ScannerOverlayProps> = ({ isActive }) => {
  return (
    <AnimatePresence>
      {isActive && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.5 }}
          className="fixed inset-0 pointer-events-none z-40 overflow-hidden"
        >
          <div 
            className="absolute inset-0 opacity-10"
            style={{
              backgroundImage: `
                linear-gradient(to right, rgba(28,102,196,0.15) 1px, transparent 1px),
                linear-gradient(to bottom, rgba(28,102,196,0.15) 1px, transparent 1px)
              `,
              backgroundSize: '40px 40px'
            }}
          />

          <motion.div
            className="absolute left-0 w-full h-[2px] bg-gradient-to-r from-transparent via-[#0066CC]/60 to-transparent shadow-[0_0_15px_rgba(0,102,204,0.3)]"
            animate={{ y: ['0vh', '100vh'] }}
            transition={{ repeat: Infinity, duration: 4, ease: 'linear' }}
          />

          <motion.div
            animate={{ opacity: [0.3, 0.8, 0.3] }}
            transition={{ repeat: Infinity, duration: 3 }}
            className="absolute inset-0"
          >
            <div className="absolute top-8 left-8 w-10 h-10 border-t-2 border-l-2 border-[#0066CC]/40" />
            <div className="absolute top-8 right-8 w-10 h-10 border-t-2 border-r-2 border-[#0066CC]/40" />
            <div className="absolute bottom-8 left-8 w-10 h-10 border-b-2 border-l-2 border-[#0066CC]/40" />
            <div className="absolute bottom-8 right-8 w-10 h-10 border-b-2 border-r-2 border-[#0066CC]/40" />
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
