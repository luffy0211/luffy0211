# E-Commerce Image Optimizer - Agent Guidelines

## Project Overview

AI-driven e-commerce clothing image batch processing tool. Upload clothing SKU images to automatically generate model try-on images, scene hero images, and white background images.

**Tech Stack:**
- Backend: FastAPI (Python 3.11+), BiRefNet (background removal), gpt-image-2 / OpenAI-compatible image API
- Frontend: Next.js 16, React 19, TypeScript, Zustand, Tailwind CSS
- Infrastructure: NVIDIA GPU support (RTX 5090D optimized)

## Architecture

```
backend/
├── routers_v2/
│   ├── tasks.py           # Task CRUD and export
│   ├── agent.py           # Agent chat, plans, confirm, adjust
│   ├── generate.py        # Floor planning, async generation, edit/regenerate
│   ├── auth.py            # Authentication
│   └── model_profiles.py  # Model profile management
├── services_v2/
│   ├── image_service.py      # gpt-image-2 image generation wrapper
│   ├── qwen_vision.py        # Product/reference understanding
│   ├── agent_orchestrator.py # Conversation and plan orchestration
│   ├── generate_service.py   # Prompt building, generation, QC/retry
│   └── db.py                 # SQLModel models and session
├── uploads/                  # User uploaded files
└── outputs/                  # Generated results

frontend/
└── src/
    ├── components/
    │   ├── GenerationPanel.tsx    # Generation control panel
    │   ├── ResultGallery.tsx      # Result display
    │   └── BackgroundLibrary.tsx  # Background library
    └── lib/
        ├── api.ts         # API client
        └── store.ts       # Zustand state management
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

## Core Features

### 1. AI Virtual Try-On (gpt-image-2)
- Upload clothing SKU + select model photo
- gpt-image-2 generates model wearing effect
- Supports categories: tops, bottoms, suits, loungewear, dresses
- Auto-matches male/female models
- Preserves model facial features and clothing details

### 2. AI Scene Composition (gpt-image-2)
- Compose try-on images into scene backgrounds
- gpt-image-2 generates natural scene images
- Maintains model posture and clothing details
- Supports multiple backgrounds batch generation
- Various interaction styles (standing, sitting, walking)

### 3. White Background Generation (BiRefNet)
- High-precision background removal (94% edge accuracy)
- GPU acceleration: RTX 5090D 5 seconds (CPU: 15-30 seconds)
- Auto-generates pure white background product images
- Suitable for e-commerce platform requirements

### 4. AI Text Templates (gpt-image-2)
- 52 preset styles (rose gold, minimalist, vintage, neon, etc.)
- Input custom text, AI generates transparent text layer
- Drag to position, freely adjust size
- Auto transparent background, clear edges

### 5. Batch Processing
- Supports 3 concurrent SKU processing
- Auto queue management, retry on failure
- Real-time progress display
- One-click ZIP download

## Key Workflows

### Image Processing Pipeline
1. **Upload** → `/api/upload` (category: skus/models/backgrounds)
2. **Virtual try-on** → `/api/try-on` (gpt-image-2)
3. **Scene composition** → `/api/jimeng/compose` (gpt-image-2)
4. **White background** → `/api/jimeng/white` or `/api/remove-bg` (BiRefNet)
5. **Text template** → `/api/text-template/generate` (gpt-image-2, optional)
6. **Download** → ZIP all generated images

### API Integration
- **Image API**: Virtual try-on, scene composition, text template generation
  - Requires `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_IMAGE_MODEL`
  - Current default image model: `gpt-image-2`
- **BiRefNet**: High-precision background removal (GPU accelerated)
  - No API key required, runs locally
  - PyTorch 2.11.0+cu130 for RTX 5090D support

## Environment Variables

Required in `.env`:
```bash
# Image API (virtual try-on + scene composition + text templates)
OPENAI_API_KEY=your_openai_api_key
OPENAI_BASE_URL=https://your-api-endpoint.com/v1
OPENAI_IMAGE_MODEL=gpt-image-2

# Legacy API keys (deprecated, kept for backward compatibility)
# KLING_ACCESS_KEY=...  # No longer used
# KLING_SECRET_KEY=...  # No longer used
# VOLC_ACCESS_KEY=...   # No longer used
# VOLC_SECRET_KEY=...   # No longer used
```

## Development Commands

```bash
# Backend
cd backend
pip install -r requirements.txt
# Install PyTorch with CUDA 13.0 for RTX 5090D
pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
uvicorn main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev  # port 3000
```

## Testing & Validation

- **Before committing**: Check for API keys in code/logs
- **Backend tests**: Run test_*.py files in backend/ directory
- **Frontend**: Manual testing in browser (no automated tests yet)
- **API testing**: Use `/api/health` endpoint to verify backend is running
- **GPU verification**: Check PyTorch CUDA availability with `torch.cuda.is_available()`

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

## Performance Data

| Operation | GPU (RTX 5090D) | CPU |
|-----------|----------------|-----|
| BiRefNet background removal | 5 seconds | 15-30 seconds |
| gpt-image-2 virtual try-on | 30-60 seconds | N/A |
| gpt-image-2 scene composition | 30-60 seconds | N/A |
| gpt-image-2 text template | 60-90 seconds | N/A |
| Full SKU pipeline | 2-3 minutes | N/A |

## Security Notes

- **File path validation**: Always use `_resolve_path()` to prevent path traversal
- **API keys**: Load from environment, never hardcode
- **CORS**: Currently allows all origins (development only)
- **File cleanup**: Old files (>7 days) auto-deleted on startup
- **Sensitive data**: Image API key must be kept secure, never commit to git

## Known Issues & Limitations

- GPU required for optimal performance (BiRefNet)
- Image API has rate limits and costs
- Large batch processing may timeout - consider queue system for production
- No user authentication (single-user tool)
- PyTorch 2.11.0+cu130 required for RTX 5090D support (sm_120 architecture)

## Technology Highlights

### gpt-image-2 Multi-Modal Generation
- **Virtual try-on**: Preserves model facial features, accurate clothing details
- **Scene composition**: Natural fusion of try-on and background, maintains posture and lighting
- **Text templates**: 52 styles, AI maintains design consistency
- **Unified API**: One image API for current generation tasks

### BiRefNet High-Precision Background Removal
- **Edge quality**: 94% hair accuracy (vs rembg 81%)
- **Transparent objects**: 78% accuracy (vs rembg 59%)
- **GPU acceleration**: RTX 5090D 5 seconds (CPU 15-30 seconds)
- **Open source**: MIT license, completely free

### Performance Optimization
- **PyTorch 2.11.0+cu130**: Full RTX 5090D support (sm_120)
- **GPU memory optimization**: float32 precision, stable operation
- **Concurrent processing**: 3 SKU concurrent, improved throughput
- **Caching**: Model lazy loading, slow first time, fast afterwards
