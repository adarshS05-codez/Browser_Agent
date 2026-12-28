import React from "react";

export default function Loader({ label = "Loading..." }) {
  return (
    <div className="loader-box">
      <div className="spinner" />
      <span>{label}</span>
    </div>
  );
}
