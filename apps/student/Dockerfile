FROM node:22-alpine
WORKDIR /workspace
COPY package.json package-lock.json* ./
COPY apps/admin/package.json apps/admin/package.json
COPY apps/student/package.json apps/student/package.json
COPY packages packages
RUN npm install
COPY apps/student apps/student
EXPOSE 5174
CMD ["npm", "run", "dev", "-w", "@exam/student"]

