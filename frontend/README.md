# Frontend — Explainable Bank Email Detection

React + Vite + Tailwind CSS + Lucide React cybersecurity dashboard for analyzing fake bank transaction emails with explainable AI insights.

## Windows CMD Quick Start

```cmd
cd frontend
npm install
npm run dev
```

Default dev URL: `http://127.0.0.1:5173`

## Production Build

```cmd
cd frontend
npm run build
```

## Backend API Configuration

The frontend connects only to the agreed backend contract:
- `GET /health`
- `POST /api/v1/analyze`
- `GET /api/v1/history`

Default API URL is `http://127.0.0.1:8000`. Override it by copying `.env.example` to `.env`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

When the backend is unreachable, the UI clearly switches to **Offline Mock Mode** (`prediction_source: "mock_data"`) so the dashboard remains demonstrable without claiming live ML results.
