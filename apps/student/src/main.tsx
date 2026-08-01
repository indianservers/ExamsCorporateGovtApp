import React from "react"; import ReactDOM from "react-dom/client"; import { QueryClient, QueryClientProvider } from "@tanstack/react-query"; import { BrowserRouter } from "react-router-dom"; import { AuthProvider, ErrorBoundary, ToastProvider } from "@exam/shared-ui"; import App from "./App"; import "./styles.css";
const queryClient = new QueryClient({defaultOptions:{queries:{retry:1,refetchOnWindowFocus:false}}});
ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><ErrorBoundary><QueryClientProvider client={queryClient}><ToastProvider><BrowserRouter><AuthProvider portal="student"><App /></AuthProvider></BrowserRouter></ToastProvider></QueryClientProvider></ErrorBoundary></React.StrictMode>);

