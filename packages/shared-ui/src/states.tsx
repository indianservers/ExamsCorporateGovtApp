import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, LoaderCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "./components";
export function LoadingScreen() { return <main className="state-page"><LoaderCircle className="spin" size={34} /><h1>Preparing your workspace</h1><p>Please wait a moment.</p></main>; }
export function NotFoundPage() { return <main className="state-page"><span className="state-code">404</span><h1>Page not found</h1><p>The page you requested does not exist or has moved.</p><Link className="btn btn-primary" to="/">Return to dashboard</Link></main>; }
export function UnauthorizedPage() { return <main className="state-page"><AlertTriangle size={40} /><h1>Access restricted</h1><p>Your account does not have permission to view this area.</p><Link className="btn btn-primary" to="/login">Return to sign in</Link></main>; }
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> { state = { failed: false }; static getDerivedStateFromError() { return { failed: true }; } componentDidCatch(error: Error, info: ErrorInfo) { console.error("Application error", error, info.componentStack); } render() { if (this.state.failed) return <main className="state-page"><AlertTriangle size={40} /><h1>Something went wrong</h1><p>Refresh the page or try again in a moment.</p><Button onClick={() => window.location.reload()}>Reload application</Button></main>; return this.props.children; } }

