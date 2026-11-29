# 学生端可访问数据清单（只读盘点）

日期：2026-11-29。目的：在不改工具的前提下，把学生端「能拿到什么」一次列清，
供后续决定哪些值得进工具、哪些只在工具内看、哪些不碰。

## 采集方式与边界

- 用已登录的浏览器会话（只读取页面所需的本地存储凭据；不复制、不读取、不记录
  cookie 与 token）。
- Playwright 以无头模式逐页打开学生端页面：站点地址按工具的顺序取（`SCHOOL_ORIGIN`
  或 `local/config.json` 的 `site.base`），再拼 `/stu/#<路由>`；只记录 `/dr/api/` 请求的
  方法、路径、请求字段名和响应字段结构，不抄字段值。
- 两轮共 **47 个页面、65 个接口路径**：第一轮 27 个数据页，第二轮补 20 个详情页与
  就业页。全部为只读浏览；唯一会写状态的接口见文末警告。
- 本文件不含姓名、学号、班级、公司、电话、token；id 统一写 `<id>`。

## 总览

| 模块 | 学生端可用性 | 说明 |
|---|---|---|
| 首页、我的、消息、办事大厅（`stuWorker`） | 可用 | 通知、私信、办事事项 |
| 第二课堂（`secondClassroom`） | 可用 | 活动、成绩单、我的活动、稿件、工资、排名 |
| 五育/素质教育（`qualityEducation`） | **不可用** | 页面能开，接口全 404，不是空数据 |
| 就业服务（`employmentService`） | 可用 | 宣讲会、双选会、招聘、资讯、咨询预约 |

## 接口清单

隐私级别：**低** = 公开信息或与本人无关；**中** = 本人数据；**高** = 他人身份、私信正文、
金额或可定位到个人的组合信息。

### 通用

| 接口 | 请求 | 响应要点 | 级别 | 备注 |
|---|---|---|---|---|
| `POST auth/info` | 无 | `id,xh,xm,xb,phone,mail,xyId,xy,zyId,zy,nj,bjId,bj,xqId,xq,xz,types,zjh` | 高 | 工具只用 `xh`（查成绩单）与 `xm`（工具内显示），其余不取 |
| `POST upms/term/select/list` | 无 | `[{termId,year,termName,defFlag,startTime,endTime}]` | 低 | `defFlag=1` 是当前学期 |
| `GET rjyXsGrxx/getPhoto` | 无 | 头像图片流 | 中 | 低价值 |
| `POST upms/security/runtime/profile` | 无 | 安全配置 | 低 | 无业务价值 |

### 首页与我的

| 接口 | 请求 | 响应要点 | 级别 | 备注 |
|---|---|---|---|---|
| `POST stu/stuNotice/myList/unRead` | `postId,pageNum,pageSize` | 未读通知 `{id,bt,fbr,fbsj,zt}`，实测 10 条 | 低 | 适合只展示条数与标题 |
| `POST stu/stuNotice/myList` | 同上 | 全部通知，实测 11 条，同上字段 | 低 | |
| `GET stu/stuNotice/info/<id>` | 无 | `{id,bt,tznr,fbr,fbsj}` | 中 | 正文，只读、不外发 |
| `GET stu/stuNotice/setReaded/<id>` | 无 | `code=1` | — | **GET 但有写副作用**，见文末 |
| `POST stu/stuColumn/selectColumn` | `nzbs` | 栏目 `{id,mc,parentId}` | 低 | |
| `POST stu/stuArticle/lists` | `columnId,pageNum,pageSize` | `{count,list}` | 低 | 当前 0 条 |
| `POST stu/stuCjb/list` | `kcmc,kcxz,xn,xq` | **404** | — | 教务成绩页不可用 |
| `POST workflow/engine/flowTask/list` | `pageNum,pageSize,status` | `{count,list}` | 中 | 我的待办，当前空 |
| `POST upms/apply/bus/select/list` | `applyId,applyTypesList,applyBusList,applySourceLists` | 空 | 低 | |
| `GET mc/mcMsg/mine` | 无 | 私信 46 条：`msgRealName,text,appName,msgType,image,video,file,readFlag,createTime` | 高 | 不建议采集或展示 |
| `GET mc/mcMsg/appList` | 无 | 消息应用 `{appId,name,logo,sum,lastTime}`，5 个 | 低 | 可展示「哪类消息多少条」 |
| `POST workflow/engine/flowEngine/listAll` | `userType,systemType` | 办事事项 4 条：`name,category,applyStartTime,applyEndTime,applyNum,description,icon` | 低 | 有截止时间，适合提醒 |
| `POST stu/stuSupportPost/getList` | `sqzt,org,pageNum,pageSize` | 勤工助学申请 `{count,list}` | 中 | 当前空 |
| `POST stu/stuSupportPost/stu/detail/<id>` | 无 | 勤工助学详情 | 中 | 需要 id |

### 第二课堂

| 接口 | 请求 | 响应要点 | 级别 | 备注 |
|---|---|---|---|---|
| `POST rjyHd/listActivity` | `pageSize,pageNum,hdmc,hdzt,jssj,kssj` | 活动 4 条：`id,hdlx,hdmc,hdkssj,hdjssj,bmkssj,bmjssj,hbzj,hddd,bmzt,cyrId` | 低 | 工具已在用 |
| `GET rjyHd/getInfo/<id>` | 无 | 活动详情 49 字段 | 低 | 工具已在用；详情页参数名不是 `id`/`hdId` |
| `POST rjyHdCyr/listMyActivity` | `hdmc,pageNum,pageSize,rdzt,xn,xq` | 我的活动 8 条：`id,cyrId,hdlx,hdmc,hdkssj,hdjssj,sjdf` | 中 | `sjdf` 是该活动实际得分 |
| `POST rjySjcj/detail` | `xn,xq,xh` | 成绩单：8 类得分与 `*Jg`、`ljjf`、`zf`、`jg` | 中 | 已固化契约 |
| `POST rjySjcj/listScoreSituation` | `xn,xq` | `bonusList` / `minusList` 加减分明细 | 中 | 已固化契约 |
| `POST rjyHdCyr/countHdlx` | `xn,xq` | 按活动类型参与次数 `{hdlx,cycs}`，3 类 | 中 | 素质画像数字 |
| `POST rjyHdCyr/countCyqk` | `xn,xq` | `{cycs,zzcs}` 参与/组织次数 | 中 | 同上 |
| `POST rjyWg/countWg` | `xn,xq` | 稿件 `{tgcs,cncs}` 通过/驳回次数 | 中 | 同上 |
| `POST rjyWgzj/listMine` | `pageNum,pageSize` | 我的稿件 48 条：`wgzt,ztfl,zzbm,dqspjd,shzt,tgxf,cnxf,tgxngz,cnxngz,ljtg,cngj,jzrq` | 中 | `tgxf/cnxf` 是通过/驳回学时；只需汇总 |
| `GET rjyWgzj/detail/<id>` | 无 | 稿件详情含正文 `zjxq`、附件 `fj` | 高 | 不建议采集 |
| `GET rjyXngzd/getMonthList` | 无 | 月份字符串数组，16 项 | 低 | |
| `POST rjyXngzd/getMonth` | `month,xh` | 虚拟工资：`sfgz,jbgz,gzjx,psbx,qqj,wxyj,gs,wjfk,sxkk` 及姓名/班级/公司 | 高 | 金额+身份，只在工具内 |
| `GET rjyRankShow/countStu` | 无 | 总人数 | 低 | |
| `GET rjyRankShow/avgGz` | 无 | 平均工时 | 低 | |
| `GET rjyRankShow/gzTopFifteen` | 无 | 前 15 名 `{xh,xm,gz}` | **高** | 他人学号+姓名，不碰 |
| `GET rjyRankShow/getMineGzSort` | 无 | 本人 `{bjpm,fgspm,pm}` | 中 | 只展示本人名次 |

### 五育 / 素质教育（当前账号全部 404）

| 接口 | 结论 |
|---|---|
| `POST edu/hd/stu/list/allActivity` | 404，活动列表不可用 |
| `POST edu/hd/stu/list/myActivity` | 404 |
| `GET edu/szda/myHdjb`、`myZtqk`、`myPjjg`、`myCyhd`、`myHdlx`、`myJjfmx` | 404，素质画像不可用 |
| `POST edu/sjbg/getList`、`edu/htlx/list`、`edu/tp/tpList` | 404 |
| `GET edu/cjd/myDetail`、`myDetail/growth` | 404 |
| `GET edu/eduStuJjfsq/details` | 404 |

结论：该模块未部署或当前账号无权限，不能当空数据展示。

### 就业服务

| 接口 | 请求 | 响应要点 | 级别 | 备注 |
|---|---|---|---|---|
| `POST jyXjh/list` | `pageNum,pageSize` | 宣讲会 4 条：`xjhId,xjzt,xjdd,xjkssj,xjjssj` | 低 | `xjzt` 是宣讲主题，不是状态 |
| `POST jySxh/xsd/listPage` | `pageNum,pageSize` | 双选会 `{count,list}` | 低 | 当前空 |
| `POST jySxh/mhd/listByMonth` | `nf,yf` | 招聘日历 | 低 | 当前空 |
| `POST jyQyGw/list` | `pageNum,pageSize,status,auditFlag,gwxz,xlyq,xzfw1,xzfw2,xqzy,gwmc` | 岗位 7 条：`gwmc,gwxz,zprs,xlyq,qymc,qyxz,xzfw,xqzy,status,llcs,tdrs,yxrs` | 低 | 公司名是内容本身，不写进仓库 |
| `GET jyQyGw/detail?gwId=&qyId=` | 查询参数 | 21 字段：`gwzz,gwyq,tdsm,fldy,createTime,auditFlag` 等 | 低 | |
| `GET jyQyGwTdjl/list` | 无 | 投递记录 | 中 | 当前空 |
| `GET jyQyGwTdjl/getTdqk` | 无 | 投递情况，`data` 为空 | 中 | |
| `POST jyXxgjLm/list` | 无 | 资讯栏目 5 个 `{id,lmmc,nrxs,createTime}` | 低 | |
| `POST jyXxglLmnr/listGateway` | `pageNum,pageSize,wzbt,lmId,nrxs,mxry` | 资讯列表 `{wzbt,lbt,llcs,createName,createTime}` | 低 | |
| `GET jyXxglLmnr/detailGateway/<id>` | 无 | 资讯正文 `{wzbt,jtnr,llcs}` | 低 | 公开资讯 |
| `GET jyJyzxShcs/detail` | 无 | 咨询审核参数 `{pbshkq,pbshtj,yyshkq,yyshtj,xspjkq}` | 低 | 无个人数据 |
| `GET jyJyzxYysz/detail` | 无 | 预约限制 `{yyxz,yycgts,yyqxts}` | 低 | |
| `GET jyJyzxYy/getWdYyList` | 无 | 我的预约 | 中 | 当前空 |

## 工具候选（供抉择，不在本文件实现）

### A. 建议进工具

1. **二课成绩单**（`rjySjcj/detail` + `listScoreSituation` + `term/select/list`）：
   总分、8 类得分、学校给的合格结果、加分明细。契约已固化。
   60 分线与分类最低分不在回包里，不能反推，只能由用户配置。
2. **我的活动与得分**（`listMyActivity`）：能回答「这条活动加了多少分」，与成绩单对账。
3. **本学期概览**（`countHdlx` + `countCyqk` + `countWg`）：参与次数、组织次数、稿件通过/驳回，
   正好是素质画像页的四个数字。
4. **未读通知**（`myList/unRead` + `mcMsg/appList`）：只显示条数与标题，不自动标已读。
5. **办事大厅事项**（`flowEngine/listAll`）：4 个事项带申请起止时间，可做截止提醒。
6. **就业信息**（`jyXjh/list`、`jySxh/xsd/listPage`、`jySxh/mhd/listByMonth`）：
   与活动报名无关，适合单独一张卡；状态按时间推导，不读不存在的前端状态字段。

### B. 只在工具内显示，不外发

1. 本人排名（`getMineGzSort` 的 `bjpm/fgspm/pm`），不碰 `gzTopFifteen`。
2. 虚拟工资（`getMonth`）：金额+姓名+班级+公司，只在「我的」页点开看。
3. 稿件学时汇总：只取 `countWg`/`listMine` 的学时字段，不取正文与附件。

### C. 不建议采集或展示

- `rjyRankShow/gzTopFifteen`：他人学号与姓名。
- `mc/mcMsg/mine`：私信正文与真实姓名。
- `rjyWgzj/detail/<id>`：稿件正文与附件。
- `auth/info` 除 `xh`/`xm` 外的字段。
- `rjyXngzd/getMonth` 的任何外发。

### D. 当前不可用

- `stu/stuCjb/list`（教务成绩）。
- `qualityEducation` 整块。

## 写副作用警告

`GET /dr/api/stu/stuNotice/setReaded/<id>` 是 **GET 但有写操作**：打开通知详情页会自动把该通知
标为已读。后续做只读采集或展示通知时，不要请求这个接口，否则会改掉用户的未读状态。

## 复现方式

按 `design/evidence/2026-11-04/school-frontend-analysis.md` 的路由清单，用 Playwright 以
已登录会话逐页打开学生端页面：站点地址按工具的顺序取（`SCHOOL_ORIGIN` 或
`local/config.json` 的 `site.base`），再拼 `/stu/#<路由>`；拦截 `/dr/api/` 请求与响应，
只记录字段名与结构。采集产物（含个人信息的原始回包与临时会话目录）不留在仓库，用完即删。

## 待办

- 由 Claude 从 A/B/C 中选定范围后，再为入选接口补 `contracts/school-api/` 样例；
  目前只有成绩单三件套已固化。
