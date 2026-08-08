# 前端开发镜像：本机没有 Node 时也能通过 Docker 跑前端
FROM node:20-alpine

WORKDIR /app

# 先装依赖再复制源码，利用层缓存
COPY package.json ./
RUN npm install --registry=https://registry.npmmirror.com

COPY . .

EXPOSE 5173

# 开发模式启动（学习阶段用；生产阶段再改为 build + nginx）
CMD ["npm", "run", "dev"]
