#!/usr/bin/env python3
"""
测试 asyncio.create_task() 是否立即启动任务
"""
import asyncio
import time


async def slow_task():
    """一个慢速任务"""
    print(f"[{time.time():.2f}] slow_task 开始执行")
    await asyncio.sleep(0.1)
    print(f"[{time.time():.2f}] slow_task 执行中...")
    await asyncio.sleep(0.1)
    print(f"[{time.time():.2f}] slow_task 完成")
    return "结果"


async def test_with_create_task():
    """测试 create_task 是否立即启动"""
    print(f"\n{'='*60}")
    print("测试 1: 使用 asyncio.create_task()")
    print(f"{'='*60}")
    
    start = time.time()
    print(f"[{start:.2f}] 调用 create_task() 之前")
    
    task = asyncio.create_task(slow_task())
    
    print(f"[{time.time():.2f}] 调用 create_task() 之后，立即返回")
    print(f"[{time.time():.2f}] 主协程继续执行其他代码...")
    
    await asyncio.sleep(0.05)  # 模拟做其他事情
    print(f"[{time.time():.2f}] 主协程做完其他事情了")
    
    print(f"[{time.time():.2f}] 现在等待任务完成...")
    result = await task
    print(f"[{time.time():.2f}] 任务结果: {result}")
    print(f"总耗时: {time.time() - start:.2f}秒\n")


async def test_with_await():
    """测试直接 await 的区别"""
    print(f"\n{'='*60}")
    print("测试 2: 直接使用 await（对比）")
    print(f"{'='*60}")
    
    start = time.time()
    print(f"[{start:.2f}] 调用 await slow_task() 之前")
    
    result = await slow_task()  # 这里会阻塞等待
    
    print(f"[{time.time():.2f}] await 返回之后")
    print(f"[{time.time():.2f}] 任务结果: {result}")
    print(f"总耗时: {time.time() - start:.2f}秒\n")


async def test_without_await():
    """测试只创建协程对象，不启动"""
    print(f"\n{'='*60}")
    print("测试 3: 只创建协程对象，不 create_task 也不 await")
    print(f"{'='*60}")
    
    start = time.time()
    print(f"[{start:.2f}] 创建协程对象（不启动）")
    
    coro = slow_task()  # 只是创建了协程对象，没有执行
    
    print(f"[{time.time():.2f}] 协程对象已创建: {coro}")
    print(f"[{time.time():.2f}] 等待 0.3 秒...")
    await asyncio.sleep(0.3)
    print(f"[{time.time():.2f}] 协程从未执行！")
    
    # 关闭协程以避免警告
    coro.close()
    print(f"总耗时: {time.time() - start:.2f}秒\n")


async def main():
    # """运行所有测试"""
    # print("\n" + "="*60)
    # print("asyncio.create_task() 行为测试")
    # print("="*60)
    
    # await test_with_create_task()
    # await test_with_await()
    # await test_without_await()
    
    # print("="*60)
    # print("结论:")
    # print("1. create_task() 会立即启动任务（加入事件循环）")
    # print("2. await 会阻塞等待任务完成")
    # print("3. 只创建协程对象不会启动任务")
    # print("="*60)
    await your_code()
async def say(delay, v):
    await asyncio.sleep(delay)
    print(v)
async def your_code():
    print(f"start time:{time.strftime('%X')}")
    task1 = asyncio.create_task(say(1,"task1"))
    task2 = asyncio.create_task(say(1,"task2"))
    await task1
    await task2
    print(f"finish time: {time.strftime('%X')}")
if __name__ == "__main__":
    asyncio.run(main())
