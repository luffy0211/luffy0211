# E-Commerce Image Optimizer - Agent Guidelines

## Project Overview

AI-driven e-commerce product image batch processing tool. Upload SKU product images to automatically generate white background images, model try-on images, and scene hero images.

**Tech Stack:**
- Backend: FastAPI (Python 3.11+), rembg (U2Net), Kling Kolors API, Volc/Jimeng API
- Frontend: Next.js 16, React 19, TypeScript, Zustand, Tailwind CSS
- Infrastructure: Docker Compose, NVIDIA GPU support

## Architecture

```
backend/
├── routers/          # API endpoints (upload, remove_bg, try_on, compose, jimeng, text_template)
├── services/         # Business logic (rembg_service, jimeng_service, image_compose)
├── uploads/          # User uploaded files
├── outputs/          # Generated results
└── main.py           # FastAPI app entry

frontend/
└── src/
    ├── app/          # Next.js pages
    ├── components/   # UI components (BackgroundLibrary, GenerationPanel, ResultGallery)
    ├── lib/          # API client (api.ts) & state management (store.ts - Zustand)
    └── types/        # TypeScript type definitions
```

## Coding Conventions

### General Principles
- **Code style**: This project was built by Claude Code - maintain consistency with existing patterns
- **Comments**: Minimal, only for complex logic or non-obvious decisions
- **Error handling**: Always use try-catch with meaningful error messages
- **Security**: Never expose API keys in logs or responses

### Python Backend
- **Style**: Follow existing code patterns (not strict PEP8)
- **Imports**: Group by stdlib → third-party → local, with blank lines between
- **Async**: Use async/await for I/O operations
- **Logging**: Use `logger.info/warning/error` instead of print (except startup messages)
- **File paths**: Always use `os.path.join()` and validate with `_resolve_path()` helper
- **API responses**: Return `{"id": str, "url": str}` for single files, include batch_id for batch operations

### TypeScript Frontend
- **Next.js version**: This is Next.js 16 with breaking changes - check `node_modules/next/dist/docs/` before making changes
- **Components**: Functional components with TypeScript
- **State**: Use Zustand store (`lib/store.ts`) for global state
- **API calls**: All API functions in `lib/api.ts`, handle errors with try-catch
- **Styling**: Tailwind CSS utility classes
- **Types**: Define in `types/index.ts`, export and reuse

## Key Workflows

### Image Processing Pipeline
1. **Upload** → `/api/upload` (category: skus/models/backgrounds)
2. **Remove background** → `/api/remove-bg` (rembg U2Net)
3. **Virtual try-on** → `/api/try-on` (Kling Kolors API)
4. **Compose images** → `/api/compose-batch` (white bg, gradient, scene hero)
5. **Download** → ZIP all generated images

### API Integration
- **Kling API**: Virtual try-on, requires `KLING_ACCESS_KEY` + `KLING_SECRET_KEY`
- **Volc/Jimeng API**: Scene composition, requires `VOLC_ACCESS_KEY` + `VOLC_SECRET_KEY`
- **Gemini API**: Text generation (optional), requires `GEMINI_API_KEY`

## Environment Variables

Required in `.env`:
```bash
KLING_ACCESS_KEY=your_kling_access_key
KLING_SECRET_KEY=your_kling_secret_key
VOLC_ACCESS_KEY=your_volc_access_key
VOLC_SECRET_KEY=your_volc_secret_key
GEMINI_API_KEY=your_gemini_api_key  # optional
```

## Development Commands

```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev  # port 3000

# Docker
docker compose up --build
```

## Testing & Validation

- **Before committing**: Check for API keys in code/logs
- **Backend tests**: Run test_*.py files in backend/ directory
- **Frontend**: Manual testing in browser (no automated tests yet)
- **API testing**: Use `/api/health` endpoint to verify backend is running

## Common Patterns

### Backend: Adding a new API endpoint
1. Create router in `routers/new_feature.py`
2. Implement service logic in `services/new_feature_service.py`
3. Register router in `main.py`: `app.include_router(new_feature.router, prefix="/api", tags=["new-feature"])`
4. Update frontend `lib/api.ts` with corresponding function

### Frontend: Adding a new component
1. Create component in `components/NewComponent.tsx`
2. Define types in `types/index.ts` if needed
3. Add state to `lib/store.ts` if global state required
4. Import and use in page components

## Security Notes

- **File path validation**: Always use `_resolve_path()` to prevent path traversal
- **API keys**: Load from environment, never hardcode
- **CORS**: Currently allows all origins (development only)
- **File cleanup**: Old files (>7 days) auto-deleted on startup

## Known Issues & Limitations

- GPU required for optimal performance (rembg, Flux models)
- Kling API has rate limits and costs
- Large batch processing may timeout - consider queue system for production
- No user authentication (single-user tool)
