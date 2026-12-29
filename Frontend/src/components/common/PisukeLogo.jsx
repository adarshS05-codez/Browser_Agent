import React from "react";

/**
 * Pisuke (Nobita's friendly orange Plesiosaur with red back spot) logo.
 */
export default function PisukeLogo({ size = 28 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Pisuke Dinosaur Logo"
    >
      {/* Soft warm rounded badge */}
      <rect
        x="2"
        y="2"
        width="60"
        height="60"
        rx="14"
        fill="#FFF7ED"
        stroke="#FED7AA"
        strokeWidth="2.5"
      />
      {/* Subtle ground shadow */}
      <ellipse cx="33" cy="49" rx="20" ry="4" fill="#E7E5E4" />
      {/* Back flippers */}
      <path
        d="M20 43C16 45 14 47 17 48C20 48.5 23 47 25 45"
        fill="#FB923C"
        stroke="#9A3412"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M44 43C48 45 52 46 50 47.5C47.5 48.5 43 47 41 45"
        fill="#FB923C"
        stroke="#9A3412"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Main orange Pisuke body & long curved neck */}
      <path
        d="M12 25C10 22 12 17 17 16.5C22 16 25 20 27 26C28.5 30 31 30 34 27C37 24 43 24 47 28C50.5 31.5 52 38 49 42C46.5 45 39 46 31 46C24 46 21 43 20 37C19 31 17 28 14 27.5C12.5 27.2 12.2 26 12 25Z"
        fill="#FB923C"
        stroke="#9A3412"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      {/* Red wavy back spot */}
      <path
        d="M32 28.5C35.5 25 42 25 46 28.5C47.5 30 48.5 32.5 47 34C45.5 35.5 43.5 33 41.5 34C39.5 35 38.5 37 36.5 36C34.5 35 33.5 32 32 28.5Z"
        fill="#DC2626"
      />
      {/* Front flipper */}
      <path
        d="M27 41C29 44.5 33 47.5 37 47.5C38.5 47.5 37.5 44.5 33 40.5"
        fill="#FDBA74"
        stroke="#9A3412"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Expressive dark green eye with white shine */}
      <ellipse cx="16.5" cy="21" rx="2" ry="2.4" fill="#14532D" />
      <circle cx="17" cy="20.2" r="0.75" fill="#FFFFFF" />
      {/* Gentle smile */}
      <path
        d="M12.5 24.8C14 25.6 16.2 25.5 17.5 24.6"
        stroke="#9A3412"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
