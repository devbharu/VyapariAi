export default function PageHead({ title, children }) {
  return (
    <header className="page-head">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
    </header>
  );
}
