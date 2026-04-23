"""
Logging utilities with performance tracking
"""
import logging
import time
import functools
from typing import Callable, TypeVar, Any
from contextlib import contextmanager

logger = logging.getLogger(__name__)

T = TypeVar('T')


@contextmanager
def log_execution_time(operation_name: str, log_level: int = logging.INFO):
    """
    Context manager to log execution time of a code block.
    
    Usage:
        with log_execution_time("API call"):
            result = await api_call()
    """
    start_time = time.time()
    try:
        yield
    finally:
        elapsed = time.time() - start_time
        logger.log(log_level, f"{operation_name} completed in {elapsed:.2f}s")


def log_performance(operation_name: str = None):
    """
    Decorator to log function execution time.
    
    Usage:
        @log_performance("Gemini API call")
        async def generate_image():
            pass
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        name = operation_name or func.__name__
        
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs) -> T:
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                elapsed = time.time() - start_time
                logger.info(f"{name} completed in {elapsed:.2f}s")
                return result
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"{name} failed after {elapsed:.2f}s: {e}")
                raise
        
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs) -> T:
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                elapsed = time.time() - start_time
                logger.info(f"{name} completed in {elapsed:.2f}s")
                return result
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"{name} failed after {elapsed:.2f}s: {e}")
                raise
        
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator


class PerformanceMonitor:
    """Monitor and track performance metrics."""
    
    def __init__(self):
        self.metrics = {}
    
    def record(self, operation: str, duration: float, success: bool = True):
        """Record a performance metric."""
        if operation not in self.metrics:
            self.metrics[operation] = {
                'count': 0,
                'total_time': 0.0,
                'success_count': 0,
                'failure_count': 0,
                'min_time': float('inf'),
                'max_time': 0.0,
            }
        
        m = self.metrics[operation]
        m['count'] += 1
        m['total_time'] += duration
        m['min_time'] = min(m['min_time'], duration)
        m['max_time'] = max(m['max_time'], duration)
        
        if success:
            m['success_count'] += 1
        else:
            m['failure_count'] += 1

        # 失败率告警检查
        from services.notification_service import check_failure_rate
        check_failure_rate(operation, m['count'], m['failure_count'])
    
    def get_stats(self, operation: str) -> dict:
        """Get statistics for an operation."""
        if operation not in self.metrics:
            return {}
        
        m = self.metrics[operation]
        avg_time = m['total_time'] / m['count'] if m['count'] > 0 else 0
        success_rate = m['success_count'] / m['count'] if m['count'] > 0 else 0
        
        return {
            'count': m['count'],
            'avg_time': avg_time,
            'min_time': m['min_time'],
            'max_time': m['max_time'],
            'success_rate': success_rate,
            'success_count': m['success_count'],
            'failure_count': m['failure_count'],
        }
    
    def get_all_stats(self) -> dict:
        """Get statistics for all operations."""
        return {op: self.get_stats(op) for op in self.metrics.keys()}
    
    def reset(self):
        """Reset all metrics."""
        self.metrics = {}


# Global performance monitor instance
performance_monitor = PerformanceMonitor()
